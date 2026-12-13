# jiangshi_acc.py — 中式殭屍的配件（2026-12-13，body-preset 實驗；從 build_jiangshi.py 搬來、對齊 MPFB 身體）
# 身體本身（軀幹、手臂）在設定檔裡上袍子色、加粗成大袖；這裡加：長袍下襬＋紅邊＋10 條破布、補子、朝珠、領口、眼睛（微光）、尖牙、
#   官帽（帽簷、紅帽頂、頂珠）、辮子、黃符（節點 talisman：遊戲裡符被打掉會隱藏、跳的時候被風掀起）、黑長指甲、布鞋。
# 失敗過的做法：
#   - 補子第一版用 H.front(z, 0, 0.04) 量胸前，量到胸口中線的凹處 → 補子埋進袍子看不到；改成 ±10 cm。
#   - 下襬第一版到腳踝、太窄、沒有破邊，bench 只有 60.8（現版 66.6）→ 下襬提高到 0.3 m 露出褲管、加寬、加破布條後 69.1。
# 執行方式：不要直接跑。humanoid_from_body.py 讀到設定檔的 "acc" 欄位，會在它自己的命名空間 exec 這個檔再呼叫 build(H)，
#   所以這裡可以直接用 bmon.py 的 prim／empty／ramp_mat／deform／set_mat／mesh_from_bm，以及 Vector、bmesh、math、W(節點)。
# 輸入 H（工具箱）：H.J('錨點')＝擺好姿勢後的世界座標（'<骨頭>'＝頭端、'<骨頭>.tail'＝尾端、'l-eye'／'r-eye'／'mouth'／'head_top'／'chin'／'face_front'），
#   H.at(節點, 世界座標)＝那個節點底下的區域座標、H.node[節點名]、H.front(z, x, tol, part)／H.back／H.side＝量身體表面（公尺）、H.rnd＝固定種子亂數。
# 輸出：在節點底下建好的配件物件（名字就是遊戲裡的零件名；材質用 ramp_mat，色階會變成每面頂點色；自發光強度 >0.3 的會在遊戲裡發光）。
# 單位：公尺、弧度（math.radians 轉）；Blender 座標 +X＝角色左手邊、−Y＝前方、+Z＝上。
# 左右：'_l'＝角色自己的左手（+X）、'_r'＝右手（−X），跟 MPFB 骨架一致（現版 V0.3.7 模型剛好相反，見 humanoid_from_body.py 檔頭）。
def build(H):
    """建這隻怪物的所有配件（humanoid_from_body.py 呼叫）。H＝工具箱，見檔頭。"""
    J, at, N = H.J, H.at, H.node
    m_robe = ramp_mat('js_robe', [(0.0, (0.03, 0.05, 0.11)), (0.6, (0.06, 0.09, 0.18)), (1.0, (0.1, 0.14, 0.25))], scale=6, rough=0.9)
    m_trim = ramp_mat('js_trim', [(0.0, (0.3, 0.07, 0.06)), (1.0, (0.45, 0.12, 0.08))], scale=6, rough=0.85)
    m_black = ramp_mat('js_black', [(0.0, (0.02, 0.02, 0.025)), (1.0, (0.06, 0.06, 0.07))], scale=6, rough=0.85)
    m_gold = ramp_mat('js_gold', [(0.0, (0.4, 0.3, 0.12)), (1.0, (0.6, 0.47, 0.2))], scale=6, rough=0.5, metal=0.6)
    m_paper = ramp_mat('js_paper', [(0.0, (0.72, 0.6, 0.22)), (1.0, (0.85, 0.74, 0.32))], scale=5, rough=0.9)
    m_ink = ramp_mat('js_ink', [(0.0, (0.5, 0.06, 0.05)), (1.0, (0.65, 0.1, 0.07))], scale=4, rough=0.8)
    m_eye = ramp_mat('js_eye', [(0.0, (0.75, 0.8, 0.5)), (1.0, (0.9, 0.95, 0.65))], scale=3, rough=0.3, emit=((0.8, 0.9, 0.5), 1.6))
    def flat(o):
        """（舊版的平面著色小工具，現在工具會統一處理，留著讓搬來的程式不用改）原樣回傳。"""
        return o
    pv = J('pelvis'); s1 = J('spine_01')
    waist_z = s1.z + 0.02; ank = 0.3
    # 長袍下半：腰到腳踝，上窄下寬（r2＝頂端比例）
    hh = (waist_z - ank) / 2
    rl = prim('cyl', 'robe_low', N['pelvis'], loc=at('pelvis', Vector((0, pv.y + 0.01, ank + hh))), scale=(0.3, 0.22, hh), seg=8, r2=0.58); set_mat(rl, m_robe)
    hm = prim('cyl', 'hem', N['pelvis'], loc=at('pelvis', Vector((0, pv.y + 0.01, ank + 0.02))), scale=(0.305, 0.225, 0.022), seg=8); set_mat(hm, m_trim)
    # 下襬破布條（概念圖袍子邊緣破爛）：沿下襬一圈 10 條，長短不一
    for k in range(10):
        a = (k + 0.5) / 10 * 2 * math.pi; L = 0.06 + 0.1 * H.rnd.random()
        cx, cy = math.sin(a) * 0.3, math.cos(a) * 0.22 + pv.y + 0.01; tx, ty = math.cos(a), -math.sin(a)
        bm = bmesh.new(); z0 = ank + 0.05
        vs = [bm.verts.new(p) for p in ((cx - tx * 0.05, cy - ty * 0.05, z0), (cx + tx * 0.05, cy + ty * 0.05, z0), (cx + tx * 0.01 + math.sin(a) * 0.02, cy + ty * 0.01 + math.cos(a) * 0.02, z0 - 0.05 - L))]
        bm.faces.new(vs)
        for v in bm.verts: v.co -= W('pelvis')
        t = mesh_from_bm('rag%d' % k, bm, N['pelvis']); set_mat(t, m_robe); so = t.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.008
    # 胸前補子、朝珠、領口
    cz = J('spine_03').z + 0.04; fy = H.front(cz, 0, 0.1)
    b = prim('cube', 'badge', N['body'], loc=at('body', Vector((0, fy - 0.006, cz))), scale=(0.085, 0.008, 0.085)); set_mat(b, m_gold)
    b2 = prim('cube', 'badge_in', N['body'], loc=at('body', Vector((0, fy - 0.015, cz))), scale=(0.055, 0.004, 0.055)); set_mat(b2, m_trim)
    nk = J('neck_01'); fy2 = H.front(nk.z - 0.06, 0, 0.04)
    bd = prim('cube', 'beads', N['body'], loc=at('body', Vector((0, fy2 - 0.01, nk.z - 0.12))), scale=(0.012, 0.008, 0.09)); set_mat(bd, m_gold)
    col = prim('cyl', 'collar', N['body'], loc=at('body', Vector((0, nk.y + 0.005, nk.z + 0.015))), scale=(0.085, 0.08, 0.03), seg=8); set_mat(col, m_trim)
    # 眼睛（淡黃綠微光）
    for nm, a in (('l', 'l-eye'), ('r', 'r-eye')):
        e = J(a) + Vector((0, -0.01, 0)); o = prim('ico', 'eye_' + nm, N['head'], loc=at('head', e), scale=(0.01, 0.006, 0.01), sub=0); set_mat(o, m_eye)
    # 尖牙
    mo = J('mouth')
    for s in (-1, 1):
        fy3 = H.front(mo.z, s * 0.014, 0.015, 'head')
        o = prim('cone', 'fang%d' % (s + 1), N['head'], loc=at('head', Vector((s * 0.014, fy3 - 0.002, mo.z + 0.004))), rot=(math.pi, 0, 0), scale=(0.006, 0.005, 0.018), offset=(0, 0, 0.018), seg=4); set_mat(o, m_paper)
    # 官帽：帽簷（上翻）＋帽頂＋頂珠；辮子
    ht = J('head_top'); hc = J('head')
    hy = (hc.y + ht.y) / 2 + 0.01
    brim = prim('cyl', 'hat_brim', N['head'], loc=at('head', Vector((0, hy, ht.z - 0.035))), scale=(0.155, 0.16, 0.03), seg=10, r2=1.25); set_mat(brim, m_black)
    crown = prim('cone', 'hat_crown', N['head'], loc=at('head', Vector((0, hy, ht.z - 0.01))), scale=(0.11, 0.115, 0.06), offset=(0, 0, 0.06), seg=10); set_mat(crown, m_trim)
    bead = prim('ico', 'hat_bead', N['head'], loc=at('head', Vector((0, hy, ht.z + 0.125))), scale=(0.022, 0.022, 0.028), sub=0); set_mat(bead, m_gold)
    by = H.back(hc.z + 0.03, 0, 0.04, 'head')
    q = prim('cyl', 'queue', N['head'], loc=at('head', Vector((0, by + 0.012, hc.z - 0.12))), scale=(0.02, 0.02, 0.2), seg=5, r2=0.5); set_mat(q, m_black)
    # 符：黃紙條從額頭垂下，紅色符文（三橫一豎）；節點 talisman（遊戲：符被打掉時隱藏、跳時被風掀起）
    ey = J('l-eye'); fz = ey.z + 0.055; ffy = H.front(fz, 0, 0.02, 'head')
    tal = empty('talisman', N['head'], loc=at('head', Vector((0, ffy - 0.008, fz))))
    p = prim('cube', 'talisman_paper', tal, loc=(0, 0, -0.1), scale=(0.034, 0.003, 0.115)); set_mat(p, m_paper)
    for k, (z, w) in enumerate(((-0.03, 0.022), (-0.07, 0.016), (-0.11, 0.022), (-0.15, 0.012))):
        o = prim('cube', 'talisman_ink%d' % k, tal, loc=(0, -0.004, z), scale=(w, 0.002, 0.007)); set_mat(o, m_ink)
    o = prim('cube', 'talisman_inkv', tal, loc=(0, -0.004, -0.09), scale=(0.005, 0.002, 0.08)); set_mat(o, m_ink)
    tal.rotation_euler = (math.radians(-8), 0, 0)
    # 長指甲（手指尖往前下）
    for s in 'lr':
        tip = J('middle_03_%s.tail' % s); hb = J('hand_' + s); d = (tip - hb).normalized()
        for k, f in enumerate(('index', 'middle', 'ring', 'pinky')):
            t = J('%s_03_%s.tail' % (f, s))
            o = prim('cone', 'nail_%s%d' % (s, k), N['fore_' + s], loc=at('fore_' + s, t), scale=(0.005, 0.005, 0.03), offset=(0, 0, 0.03), seg=4); set_mat(o, m_black)
            o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    # 鞋（黑布鞋＋白底）
    for s in 'lr':
        f0 = J('foot_' + s); f1 = J('ball_%s.tail' % s); c = (f0 + f1) / 2
        o = prim('cube', 'shoe_' + s, N['shin_' + s], loc=at('shin_' + s, Vector((c.x, c.y, 0.045))), scale=(0.05, abs(f1.y - f0.y) / 2 + 0.03, 0.035)); set_mat(o, m_black)
        o = prim('cube', 'sole_' + s, N['shin_' + s], loc=at('shin_' + s, Vector((c.x, c.y, 0.008))), scale=(0.052, abs(f1.y - f0.y) / 2 + 0.032, 0.008)); set_mat(o, m_paper)
