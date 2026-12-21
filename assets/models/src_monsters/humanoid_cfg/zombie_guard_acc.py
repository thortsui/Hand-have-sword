# zombie_guard_acc.py — 盔甲亡靈衛兵的配件（概念圖 C）：開臉圓頂頭盔、骷髏臉（眼窩、鼻洞、牙齒）、護頸、胸甲背甲、兩層肩甲、臂甲、腰帶、腿甲、膝甲、破戰裙、破披風
# 盔甲左右對稱（同一段程式做兩邊）；披風、戰裙的破邊是隨機的（刻意不對稱）。
# 多三個會動的剛體節點：cape_u（掛在 body，肩胛）→ cape_l（披風下半截）、tabard（掛在 pelvis，前面的戰裙）；遊戲的 loadZombieModel 會自動認得（VAT 多三個零件）
# 畫質旋鈕 rz：seg 每圈段數、cape 披風左右格數、crow 披風上下格數、teeth、lite＝低畫質省略臂甲細節
def build(H):
    exec(compile(open(os.path.join(CFG_DIR, 'zombie_acc_lib.py'), encoding='utf8').read(), 'zombie_acc_lib.py', 'exec'), globals()); L = make_lib(H)
    J, rnd = H.J, H.rnd; RZ = dict(seg=10, cape=4, crow=3, teeth=4, lite=0); RZ.update(H.cfg.get('rz', {})); S_ = RZ['seg']; lite = RZ['lite']
    m_iron = ramp_mat('zg_iron', [(0.0, (0.40, 0.21, 0.11)), (0.22, (0.36, 0.28, 0.24)), (0.42, (0.42, 0.40, 0.40)), (0.8, (0.57, 0.55, 0.55)), (1.0, (0.70, 0.68, 0.67))])   # 低端＝鏽
    m_trim = ramp_mat('zg_trim', [(0.0, (0.17, 0.13, 0.11)), (1.0, (0.32, 0.25, 0.20))]); m_red = ramp_mat('zg_red', [(0.0, (0.28, 0.05, 0.05)), (0.6, (0.45, 0.09, 0.08)), (1.0, (0.58, 0.15, 0.12))])
    m_dark = ramp_mat('zg_dark', [(0.0, (0.06, 0.04, 0.04)), (1.0, (0.12, 0.08, 0.07))]); m_bone = ramp_mat('zg_bone', [(0.0, (0.66, 0.63, 0.48)), (1.0, (0.88, 0.85, 0.68))])
    m_eye = ramp_mat('zg_eye', [(0.0, (0.85, 0.10, 0.04)), (1.0, (1.0, 0.25, 0.10))], emit=((1.0, 0.15, 0.08), 2.0))
    # ---- 骷髏臉 ----
    le, re_, mo, hd, tp = J('l-eye'), J('r-eye'), J('mouth'), J('head'), J('head_top'); xa = Vector((1, 0, 0)); PIT = math.radians(16); fw = Vector((0, -math.cos(PIT), -math.sin(PIT))); fw = (fw - xa * fw.dot(xa)).normalized(); upv = fw.cross(xa); upv = upv if upv.z > 0 else -upv   # 臉的俯角（設定檔 pose：16＋8−8）
    ec = (le + re_) / 2; mo = ec - upv * ((ec - J('chin')).dot(upv) * 0.68)   # 嘴＝眼睛到下巴的 68%（MPFB 的 mouth 錨點是下顎關節高度，太高，會貼到鼻子上）
    for s, e in (('l', le), ('r', re_)):
        p = L.hit(('head',), e + fw * 0.3, e - fw * 0.1) or e
        L.disc('socket_' + s, 'head', p - fw * 0.001, fw, 0.026, 0.021, m_dark, 0.014, 4 if lite else 6, x_ax=xa); L.disc('eye_' + s, 'head', p + fw * 0.005, fw, 0.0125, 0.0095, m_eye, 0.013, 6 if S_ > 9 else 4, x_ax=xa)
    ns = ec * 0.38 + mo * 0.62; p = L.hit(('head',), ns + fw * 0.3, ns - fw * 0.1) or ns; p = p - fw * 0.003
    if not lite: L.disc('nose', 'head', p, fw, 0.012, 0.018, m_dark, 0.012, 3, roll=math.pi / 2, x_ax=xa)
    p = (L.hit(('head',), mo + fw * 0.3, mo - fw * 0.1) or mo); p = p - fw * 0.008; L.disc('maw', 'head', p, fw, 0.034, 0.015, m_dark, 0.018, 4 if lite else 6, x_ax=xa); nt_ = RZ['teeth']
    for i in range(nt_):
        k = (i + 0.5) / nt_ - 0.5
        for up_ in ((1, -1) if nt_ > 4 else (1,)): L.disc('tooth%d%d' % (i, up_), 'head', p + xa * k * 0.054 + upv * 0.0065 * (up_ if nt_ > 4 else 0) + fw * (0.007 - 0.02 * k * k * 4 * 0.6), fw, 0.026 / nt_ * 1.25, 0.0062 if nt_ > 4 else 0.011, m_bone, 0.012, 4, roll=math.pi / 4, x_ax=xa)
    # ---- 頭盔：額頭以上整圈圓頂、額環、護頰＋後頸（臉露出來）、頂稜 ----
    ax0 = Vector((0, (hd.y + tp.y) / 2 + 0.0, 0)); zb = le.z + 0.03; zt = tp.z + 0.022; cy = (L.front(('head',), 0, zb).y + L.front(('head',), 0, zb, True).y) / 2; a = Vector((0, cy, zb)); b = Vector((0, cy, zt))
    def helm_r(t, an):   # 頭盔＝橢圓頂：底圈量頭的寬、深再加 1.8 公分
        return (HX * HY / math.sqrt((HY * math.sin(an)) ** 2 + (HX * math.cos(an)) ** 2)) * math.sqrt(max(0.0, 1 - (t * 0.999) ** 2.3))
    q = L.hit(('head',), a + Vector((0.4, 0, 0)), a); HX = (q - a).length + (0.03 if lite else 0.02); HY = abs(L.front(('head',), 0, zb).y - cy) + (0.03 if lite else 0.02)
    ts = (0.0, 0.6, 0.97) if lite else (0.0, 0.45, 0.8, 0.98) if S_ < 12 else (0.0, 0.25, 0.5, 0.7, 0.86, 0.95, 0.995)
    L.shell('sm_helm', 'head', a, b, ts, (), m_iron, N_=S_, rad=helm_r, thick=0.01)
    L.shell('sm_brow', 'head', a + Vector((0, 0, -0.008)), a + Vector((0, 0, 0.018)), (0.0, 1.0), (), m_trim, N_=S_, rad=lambda t, an: helm_r(0, an) + 0.008, thick=0.02)
    L.shell('sm_cheek', 'head', a + Vector((0, 0.0, 0.004)), a + Vector((0, 0.012, -0.115)), (0.0, 0.5, 1.0) if S_ > 9 else (0.0, 1.0), (), m_iron, N_=max(4, S_ * 2 // 3), arc=(62, 298), rad=lambda t, an: helm_r(0, an) - 0.003 + 0.012 * t, thick=0.008, inner=not lite)
    if not lite:
        cr = [[Vector((sx * 0.009, cy + HY * 1.02 * math.cos(g) , zb + (zt - zb + 0.012) * max(0.0, math.sin(g)) ** 0.8)) for sx in (-1, 1)] for g in [math.pi * (0.04 + 0.92 * i / 6) for i in range(7)]]
        L.strip('sm_crest', 'head', cr, m_trim, 0.03, nrm=Vector((0, 0, 1)))
    # ---- 護頸、胸甲、背甲（量軀幹表面往外包）----
    nk, s1, s2, s3, pv = J('neck_01'), J('spine_01'), J('spine_02'), J('spine_03'), J('pelvis'); T = ('torso',)
    L.shell('sm_gorget', 'body', nk + (hd - nk) * 0.45, nk + Vector((0, 0.012, -0.045)), (0.0, 1.0) if S_ < 12 else (0.0, 0.6, 1.0), (), m_trim, N_=S_, rad=lambda t, an: 0.088 + 0.05 * t, thick=0.012)
    ca, cb = s3.lerp(nk, 0.78), s1.lerp(s2, 0.55); ts = (0.0, 1.0) if lite else (0.0, 0.5, 1.0) if S_ < 12 else (0.0, 0.2, 0.45, 0.7, 0.88, 1.0)
    ridge = lambda t, an: 0.02 * math.exp(-(math.sin(an / 2) * 7) ** 2) * (1 - abs(t - 0.45)) + 0.012 * math.sin(math.pi * min(1, t * 1.3))   # 胸甲中稜＋鼓起
    L.shell('sm_breast', 'body', ca, cb, ts, T, m_iron, extra=0.014, N_=max(6, S_ * 2 // 3 // 2 * 2), arc=(-82, 82), bump=ridge, thick=0.01, rim0=False)
    if not lite: L.shell('sm_back', 'body', ca, cb, (0.0, 1.0) if S_ < 12 else (0.0, 0.35, 0.7, 1.0), T, m_iron, extra=0.012, N_=max(4, S_ // 2), arc=(96, 264), thick=0.01, rim0=False)
    # 腰帶＋扣環
    wa, wb = Vector((0, s1.y, s1.z + 0.05)), Vector((0, s1.y, s1.z - 0.012)); L.shell('sm_belt', 'pelvis', wa, wb, (0.0, 1.0), ('torso', 'hip'), m_trim, extra=0.022, N_=S_, thick=0.014)
    p = L.front(('torso', 'hip'), 0, s1.z + 0.018)
    if not lite: L.disc('buckle', 'pelvis', p + Vector((0, -0.026, 0)), Vector((0, -1, 0)), 0.036, 0.036, m_iron, 0.02, 4 if lite else 8)
    # ---- 手腳（左右同一段程式）----
    for s, sg in (('l', 1), ('r', -1)):
        sh, el, wr = J('upperarm_' + s), J('lowerarm_' + s), J('hand_' + s); ua = (el - sh).normalized(); up = (Vector((sg * 0.55, 0, 1)) - ua * 0.1).normalized()
        L.dome('sm_paul0_' + s, 'arm_' + s, sh + Vector((sg * 0.012, 0.005, 0.0)), (0.108, 0.115, 0.098), m_iron, S_, 2 if lite else 3 if S_ < 12 else 6, up)
        L.shell('sm_paul1_' + s, 'arm_' + s, sh, el, (0.28, 0.62) if S_ < 12 else (0.28, 0.45, 0.62), ('upper_' + s,), m_iron, extra=lambda t, an: 0.024 + 0.03 * (t - 0.28), N_=max(6, S_ * 3 // 4), rmin=0.045, thick=0.012, rim0=False)
        if S_ >= 12: L.shell('sm_paul2_' + s, 'arm_' + s, sh, el, (0.18, 0.4), ('upper_' + s,), m_trim, extra=lambda t, an: 0.034 + 0.03 * (t - 0.18), N_=S_ * 3 // 4, rmin=0.045, thick=0.012)
        if not lite: L.dome('sm_elbow_' + s, 'fore_' + s, el + Vector((sg * 0.012, 0.012, 0)), (0.052, 0.052, 0.05), m_trim, max(6, S_ // 2), 2 if S_ < 12 else 4, Vector((sg * 0.6, 0.8, -0.2)))
        L.shell('sm_vamb_' + s, 'fore_' + s, el, wr, (0.2, 0.95) if S_ < 12 else (0.2, 0.55, 0.9, 0.97), ('lower_' + s,), m_iron, extra=lambda t, an: 0.012 + 0.012 * abs(t - 0.55), N_=max(6, S_ * 2 // 3), thick=0.009, rim0=False)
        hp, kn, an_ = J('thigh_' + s), J('calf_' + s), J('foot_' + s)
        L.shell('sm_tasset_' + s, 'leg_' + s, hp, kn, (0.12, 0.58) if S_ < 12 else (0.12, 0.35, 0.58), ('thigh_' + s,), m_iron, extra=lambda t, an: 0.018 + 0.02 * t, N_=max(4, S_ // 2), arc=(-60, 120) if sg > 0 else (-120, 60), rmin=0.06, thick=0.01, rim0=False)
        L.dome('sm_knee_' + s, 'shin_' + s, kn + Vector((0, -0.012, 0.0)), (0.066, 0.075, 0.07), m_trim, 4 if lite else max(6, S_ // 2), 1 if lite else 2 if S_ < 12 else 4, Vector((0, -1, 0.15)))
        L.shell('sm_greave_' + s, 'shin_' + s, kn, an_, (0.16, 0.45, 0.86) if S_ > 9 else (0.16, 0.86), ('calf_' + s,), m_iron, extra=lambda t, an: 0.014 + 0.008 * abs(t - 0.5), N_=max(6, S_ * 2 // 3), thick=0.009, rim0=False)
    # ---- 前面的破戰裙 ----
    q = L.front(('hip', 'torso'), 0, pv.z + 0.02) or Vector((0, pv.y - 0.12, pv.z)); y0 = q.y - 0.045; z0 = s1.z - 0.0; L.child('tabard', 'pelvis', (0, y0 + 0.02, z0)); nc = max(2, RZ['cape'] - 1); rows = []; nr = 1 if lite else 2 if S_ < 12 else 5
    for j in range(nr + 1):
        t = j / nr; row = []
        for i in range(nc + 1):
            u = i / nc - 0.5; L_ = 0.36 * (t if j < nr else 1 + rnd.uniform(-0.32, 0.12)); row.append(Vector((u * (0.17 + 0.05 * t), y0 - 0.10 * t + 0.012 * math.sin(u * 9 + 1) + 0.09 * u * u, z0 - L_)))
        rows.append(row)
    L.strip('sm_tabard', 'tabard', rows, m_red, 0.007)
    # ---- 破披風：上半掛肩胛、下半接在上半的下緣（共用同一條樞紐線）；從肩後垂直垂下、離開屁股和小腿 ----
    zc = J('upperarm_l').z + 0.045; q = L.front(T, 0, zc - 0.05, True) or Vector((0, 0.05, zc)); yb = q.y + 0.012; zm, ze = 0.88, 0.36; NC, NR = RZ['cape'], RZ['crow']
    ybutt = (L.front(('hip', 'torso'), 0.06, pv.z, True) or Vector((0, 0.12, 0))).y + 0.075
    def cape_pt(u, z, wob=0.0):
        t = (zc - z) / (zc - ze); w = 0.40 + 0.26 * t ** 0.8; tm = min(1.0, (zc - z) / (zc - zm)); y = yb + (ybutt - yb) * tm ** 0.8 + 0.14 * max(0.0, (zm - z) / (zm - ze))
        return Vector((u * w, y + 0.022 * math.sin(u * 15 + 0.6) * (0.3 + t) - 0.05 * (2 * u) ** 2 * (1 - tm), z + wob))
    L.child('cape_u', 'body', (0, yb, zc)); L.child('cape_l', 'cape_u', (0, ybutt, zm)); jag = lambda k, d, s_: d * (random.Random(k * 7 + s_).uniform(0.2, 1.0) if k % 2 else 0.0)
    R1 = [[cape_pt(i / NC - 0.5, zc + (zm - zc) * j / NR) for i in range(NC + 1)] for j in range(NR + 1)]
    R2 = [[cape_pt((i / NC - 0.5) * (1 - (0.08 * ((j + i) % 2) if i in (0, NC) else 0) * (j > 0)), zm + (ze - zm) * j / NR + (jag(i, 0.17, 5) if j == NR else 0)) for i in range(NC + 1)] for j in range(NR + 1)]
    back = Vector((0, 1, 0)); L.strip('sm_cape_u', 'cape_u', R1, m_red, 0.009, nrm=back); L.strip('sm_cape_l', 'cape_l', R2, m_red, 0.009, nrm=back)
