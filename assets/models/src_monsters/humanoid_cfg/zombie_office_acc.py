# zombie_office_acc.py — 腐爛上班族的配件（概念圖 A）：眼窩＋紅眼、爛嘴＋牙、亂髮、襯衫領子、鬆領帶、沒塞的破下襬、破袖口、褲腳
# 執行方式同其他 *_acc.py（humanoid_from_body.py 呼叫 build(H)）；殼、布條工具在 zombie_acc_lib.py。畫質旋鈕 rz：seg 每圈段數、hair 頭髮數、teeth 牙齒數、cuff 有沒有褲腳
def build(H):
    exec(compile(open(os.path.join(CFG_DIR, 'zombie_acc_lib.py'), encoding='utf8').read(), 'zombie_acc_lib.py', 'exec'), globals()); L = make_lib(H)
    J, rnd = H.J, H.rnd; RZ = dict(seg=8, hair=10, teeth=3, cuff=1); RZ.update(H.cfg.get('rz', {})); sg_ = RZ['seg']
    m_shirt = ramp_mat('zo_shirt', [(0.0, (0.40, 0.50, 0.64)), (0.5, (0.54, 0.65, 0.80)), (1.0, (0.68, 0.78, 0.90))])
    m_tie = ramp_mat('zo_tie', [(0.0, (0.10, 0.10, 0.16)), (1.0, (0.20, 0.20, 0.30))]); m_pant = ramp_mat('zo_pant', [(0.0, (0.16, 0.16, 0.20)), (1.0, (0.27, 0.27, 0.32))])
    m_hair = ramp_mat('zo_hair', [(0.0, (0.09, 0.065, 0.05)), (1.0, (0.18, 0.13, 0.10))]); m_dark = ramp_mat('zo_dark', [(0.0, (0.10, 0.05, 0.05)), (1.0, (0.18, 0.09, 0.08))])
    m_tooth = ramp_mat('zo_tooth', [(0.0, (0.62, 0.58, 0.40)), (1.0, (0.82, 0.78, 0.60))]); m_eye = ramp_mat('zo_eye', [(0.0, (0.80, 0.10, 0.05)), (1.0, (0.95, 0.22, 0.10))], emit=((0.9, 0.15, 0.08), 2.0))
    # ---- 臉：眼窩（深色扁片）＋紅眼、張開的爛嘴＋牙齒；方向跟著頭歪 ----
    le, re_, mo, hd, tp = J('l-eye'), J('r-eye'), J('mouth'), J('head'), J('head_top')
    xa = (le - re_).normalized(); PIT = math.radians(17); fw = Vector((0, -math.cos(PIT), -math.sin(PIT))); fw = (fw - xa * fw.dot(xa)).normalized(); upv = fw.cross(xa); upv = upv if upv.z > 0 else -upv   # 臉的朝向＝脊椎＋脖子＋頭的俯角（設定檔 pose：17＋10−10）
    ec = (le + re_) / 2; mo = ec - upv * ((ec - J('chin')).dot(upv) * 0.68)   # 嘴＝眼睛到下巴的 68%（MPFB 的 mouth 錨點是下顎關節高度，太高，會貼到鼻子上）
    for s, e in (('l', le), ('r', re_)):
        p = L.hit(('head',), e + fw * 0.3, e - fw * 0.1) or e
        L.disc('socket_' + s, 'head', p - fw * 0.001, fw, 0.025, 0.018, m_dark, 0.012, 6 if sg_ > 7 else 4, x_ax=xa); L.disc('eye_' + s, 'head', p + fw * 0.004, fw, 0.0145, 0.0095, m_eye, 0.012, 6 if sg_ > 9 else 4, x_ax=xa)
    p = (L.hit(('head',), mo + fw * 0.3, mo - fw * 0.1) or mo); p = p - fw * 0.007; L.disc('maw', 'head', p, fw, 0.028, 0.019, m_dark, 0.018, 6 if sg_ > 7 else 4, x_ax=xa)   # 往臉裡推 0.7 公分：側面看不會凸出嘴唇
    for i in range(RZ['teeth']):
        k = (i + 0.5) / RZ['teeth'] - 0.5; L.disc('tooth%d' % i, 'head', p + xa * k * 0.042 + upv * (0.011 - 0.02 * (i % 2)) + fw * 0.006, fw, 0.0055, 0.006, m_tooth, 0.011, 4, roll=math.pi / 4, x_ax=xa)
    # ---- 頭髮：一頂髮帽（髮際線前高後低、邊緣參差）＋亂翹的髮束（根部插進髮帽）----
    ha = Vector((tp.x, tp.y + 0.012, tp.z - 0.004)); hb = Vector((hd.x, (hd.y + tp.y) / 2 + 0.03, le.z - 0.015)); hb = Vector((hb.x * 0.5 + tp.x * 0.5, hb.y, hb.z))
    L.shell('sm_haircap', 'head', ha, hb, (0.03, 0.35, 0.7, 1.0) if sg_ < 14 else (0.02, 0.15, 0.35, 0.6, 0.8, 1.0), ('head',), m_hair, extra=lambda t, a: 0.005 + 0.017 * (1 - t), N_=max(7, sg_ * 2 // 3), jag=0.14, seed=21, tf=lambda t, a: t * (0.33 + 0.67 * (0.5 - 0.5 * math.cos(a)) ** 0.6))
    hc = (hd + tp) / 2 + Vector((0, 0.015, 0.012)); bm = bmesh.new(); n = RZ['hair']
    for i in range(n):
        u = (i + 0.5) / n; an = i * 2.399 + 0.4; el = math.radians(82 - 112 * u); d = Vector((math.cos(el) * math.sin(an), math.cos(el) * math.cos(an), math.sin(el)))
        if d.y < -0.2 and d.z < 0.62: d = Vector((d.x * 1.1, -0.62, 0.3 + 0.5 * rnd.random())).normalized()   # 前額：只長在髮際線以上
        q = L.hit(('head',), hc + d * 0.4, hc)
        if q is None: continue
        L.spike(bm, q + d * (0.032 if d.y < -0.2 else 0.02), (d * 0.8 + Vector((rnd.uniform(-0.7, 0.7), rnd.uniform(-0.9, 0.3), 0.35 * d.z - 0.55 * (1 - d.z) + rnd.uniform(-0.2, 0.25)))).normalized(), rnd.uniform(0.045, 0.07), 0.022 if n > 30 else 0.03 if n > 14 else 0.042)
    L.add('hair', 'head', bm, m_hair)
    # ---- 襯衫：沒塞進去的下襬（破邊）、袖口、領子 ----
    s1, pv, nk, s3 = J('spine_01'), J('pelvis'), J('neck_01'), J('spine_03')
    TH = ('torso', 'hip', 'thigh_l', 'thigh_r'); top = Vector((0, pv.y + 0.005, s1.z + 0.05)); bot = Vector((0, pv.y, pv.z - 0.02))
    L.shell('sm_hem', 'pelvis', top, bot, (0.0, 0.5, 1.0) if sg_ > 7 else (0.0, 1.0), TH, m_shirt, extra=lambda t, a: 0.012 + 0.018 * t, N_=2 * (sg_ // 2) + 2, jag=0.55, seed=3, inner=True)
    for s in 'lr':
        el, wr = J('lowerarm_' + s), J('hand_' + s); L.shell('sm_sleeve_' + s, 'fore_' + s, el, wr, (0.02, 0.45) if s == 'l' else (0.02, 0.3), ('lower_' + s,), m_shirt, extra=lambda t, a: 0.01 + 0.016 * t, N_=2 * (sg_ // 3) + 2, jag=0.28, seed=5 if s == 'l' else 9, inner=True)
        if RZ['cuff']: kn, an_ = J('calf_' + s), J('foot_' + s); L.shell('sm_cuff_' + s, 'shin_' + s, kn, an_, (0.62, 0.86), ('calf_' + s,), m_pant, extra=lambda t, a: 0.006 + 0.03 * (t - 0.6), N_=2 * (sg_ // 3) + 2, jag=0.1, seed=13 if s == 'l' else 17, inner=True)
    # 領子：脖子前面兩片尖領（貼胸口）＋後面一圈
    cb = nk + Vector((0, 0.0, -0.015)); ct = cb + (J('head') - nk) * 0.5
    L.shell('sm_collar', 'body', ct, cb, (0.0, 1.0), ('torso',), m_shirt, extra=0.012, N_=max(5, sg_ // 2), arc=(50, 310), thick=0.007, inner=True)
    def chest(x, z, o): q = L.front(('torso',), x, z); return (q if q else Vector((x, s3.y - 0.1, z))) + Vector((0, -o, 0))
    zt = nk.z - 0.045
    for sx in (1, -1): L.strip('sm_lapel%d' % sx, 'body', [[chest(sx * 0.012, zt + 0.02, 0.014), chest(sx * 0.07, zt + 0.045, 0.012)], [chest(sx * 0.035, zt - 0.055, 0.013), chest(sx * 0.062, zt - 0.035, 0.012)]], m_shirt, 0.007)
    # ---- 鬆掉的領帶：貼著胸口往下、下半截離開身體垂著（駝背時布會垂直垂下）----
    k0 = chest(0, zt, 0.018); L.strip('sm_knot', 'body', [[k0 + Vector((-0.02, 0, 0.012)), k0 + Vector((0.02, 0, 0.012))], [k0 + Vector((-0.013, -0.004, -0.028)), k0 + Vector((0.013, -0.004, -0.028))]], m_tie, 0.018)
    rows = []; zb = s1.z + 0.07; nr = 3 if sg_ < 9 else 5
    for i in range(nr + 1):
        t = i / nr; z = zt - 0.02 + (zb - zt + 0.02) * t; w = 0.013 + 0.019 * t; xo = 0.03 * t * t; c = chest(xo, z, 0.016); c.y = min(c.y, k0.y + 0.03 + 0.03 * t); rows.append([c + Vector((-w, 0, 0)), c + Vector((w, 0, 0))])
    e = (rows[-1][0] + rows[-1][1]) / 2 + Vector((0, 0, -0.04)); rows.append([e + Vector((-0.003, 0, 0)), e + Vector((0.003, 0, 0))]); L.strip('sm_tie', 'body', rows, m_tie, 0.007)
