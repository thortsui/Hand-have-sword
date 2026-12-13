# knight_acc.py — 暗影騎士的配件（2026-12-13，body-preset 實驗；從 build_knight.py 搬來、對齊 MPFB 身體）
# 身體本身在設定檔裡上板甲／鎖子甲色、加粗；頭被桶盔蓋住所以設定檔 hide 了 head（頭的錨點還是可以用）。
# 這裡加：桶盔＋圓頂＋頂冠＋紫光視縫、flame_head（空物件，遊戲用 shader 長出紫火）、三層肩甲、膝甲、護手、腰帶、鎖子裙、腿甲片、
#   碎布 4 條、披風、鳶形盾＋紫十字（左前臂）、長劍＋紫光血槽（右手）。
# 失敗過的做法：
#   - 第一輪劍沿著腿垂下、肩甲太大、盔甲太黑 → bench 53.4（現版 55.5）。劍改用方向向量對準「右外側前下」、肩甲縮 15%、盾放大 15%、
#     設定檔板甲色階調亮後 66.8。
#   - 劍尖會碰到地面以下：工具第一版用全部零件的最低點著地，整隻被抬高 1.3 cm；工具已改成只看腳。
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
    m_iron = ramp_mat('kn_iron', [(0.0, (0.02, 0.02, 0.025)), (0.5, (0.07, 0.07, 0.08)), (0.8, (0.16, 0.16, 0.18)), (1.0, (0.3, 0.29, 0.3))], scale=9, rough=0.45, metal=0.9)
    m_chain = ramp_mat('kn_chain', [(0.0, (0.03, 0.03, 0.035)), (1.0, (0.2, 0.2, 0.22))], scale=180, kind='voronoi', rough=0.5, metal=0.8)
    m_cloth = ramp_mat('kn_cloth', [(0.0, (0.01, 0.01, 0.012)), (0.6, (0.05, 0.04, 0.06)), (1.0, (0.1, 0.08, 0.11))], scale=25, detail=8, rough=0.95)
    m_leather = ramp_mat('kn_leather', [(0.0, (0.02, 0.015, 0.012)), (1.0, (0.08, 0.06, 0.05))], scale=30, rough=0.7)
    m_glow = ramp_mat('kn_glow', [(0.0, (0.55, 0.2, 1.0)), (1.0, (0.8, 0.5, 1.0))], scale=3, rough=0.2, emit=((0.6, 0.25, 1.0), 5))
    m_blade = ramp_mat('kn_blade', [(0.0, (0.25, 0.25, 0.28)), (1.0, (0.55, 0.55, 0.6))], scale=20, rough=0.25, metal=1.0)
    def bev(o, w=0.012):
        """（目前沒用到）給零件加一圈倒角修改器。"""
        b = o.modifiers.new('bev', 'BEVEL'); b.width = w; b.segments = 1; b.limit_method = 'ANGLE'; return o
    # 頭盔：桶狀＋圓頂＋頂冠＋一字視縫（紫光）；頭上紫火（遊戲用 shader 長：flame_ 空物件）
    hc = J('head'); ht = J('head_top'); ey = J('l-eye')
    hy = (hc.y + J('face_front').y) / 2 + 0.01; hz = (hc.z + ht.z) / 2 - 0.01; hr = 0.15
    helm = prim('cyl', 'helm', N['head'], loc=at('head', Vector((0, hy, hz))), scale=(hr, hr * 1.06, (ht.z - hc.z) / 2 + 0.03), seg=12); set_mat(helm, m_iron)
    top = prim('sphere', 'helmtop', N['head'], loc=at('head', Vector((0, hy, hz + (ht.z - hc.z) / 2 + 0.02))), scale=(hr, hr * 1.06, 0.09), u=12, v=6); set_mat(top, m_iron)
    cr = prim('cube', 'crest', N['head'], loc=at('head', Vector((0, hy + 0.02, ht.z + 0.1))), scale=(0.012, hr * 0.9, 0.05)); set_mat(cr, m_iron)
    vz = ey.z + 0.005
    v = prim('cube', 'visor', N['head'], loc=at('head', Vector((0, hy - hr * 1.06 - 0.004, vz))), scale=(0.1, 0.012, 0.012)); set_mat(v, m_glow)
    empty('flame_head', N['head'], loc=at('head', Vector((0, hy + 0.02, ht.z + 0.14))))
    # 肩甲（三層，左右）
    for s in 'lr':
        sg = 1 if s == 'l' else -1; sh = J('upperarm_' + s)
        for k in range(3):
            o = prim('sphere', 'pauldron%d_%s' % (k, s), N['arm_' + s], loc=at('arm_' + s, sh + Vector((sg * (0.03 + k * 0.015), 0, 0.05 - k * 0.07))), scale=(0.136 - k * 0.013, 0.128 - k * 0.01, 0.075), u=12, v=6); set_mat(o, m_iron)
        kn = J('calf_' + s); fy = H.front(kn.z, kn.x, 0.06)
        o = prim('sphere', 'knee_' + s, N['leg_' + s], loc=at('leg_' + s, Vector((kn.x, fy + 0.02, kn.z + 0.02))), scale=(0.075, 0.05, 0.075), u=10, v=6); set_mat(o, m_iron)
        # 護手（拳頭蓋一顆）
        hd = H.fist(s)['c']   # 解剖修正：護手包在拳頭（握持點）上
        o = prim('sphere', 'gauntlet_' + s, N['fore_' + s], loc=at('fore_' + s, hd), scale=(0.065, 0.075, 0.075), u=10, v=6); set_mat(o, m_iron)
    # 腰帶、鎖子裙、腿甲片、碎布
    s1 = J('spine_01'); pv = J('pelvis')
    o = prim('cyl', 'belt', N['body'], loc=at('body', Vector((0, s1.y + 0.0, s1.z + 0.02))), scale=(0.2, 0.15, 0.035), seg=12); set_mat(o, m_leather)
    sk = prim('cyl', 'skirt', N['pelvis'], loc=at('pelvis', Vector((0, pv.y, pv.z - 0.12))), scale=(0.24, 0.18, 0.16), r2=0.82, seg=12); set_mat(sk, m_chain)
    deform(sk, lambda v: Vector((v.x * (1 + 0.25 * max(0, -v.z / 0.16)), v.y * (1 + 0.25 * max(0, -v.z / 0.16)), v.z)))
    for s, sg in (('l', 1), ('r', -1)):
        o = prim('cube', 'tasset_' + s, N['pelvis'], loc=at('pelvis', Vector((sg * 0.17, pv.y - 0.09, pv.z - 0.08))), rot=(0.15, 0, -sg * 0.2), scale=(0.09, 0.025, 0.12)); set_mat(o, m_iron)
    for k, (x, L, rz) in enumerate(((-0.12, 0.42, 0.1), (-0.03, 0.55, -0.05), (0.07, 0.38, 0.08), (0.15, 0.5, -0.12))):
        bm = bmesh.new(); y0 = pv.y - 0.2; z0 = pv.z - 0.05
        a = bm.verts.new((x - 0.045, y0, z0)); b2 = bm.verts.new((x + 0.045, y0, z0)); c = bm.verts.new((x + 0.02 + rz * 0.2, y0 - 0.02, z0 - L)); d = bm.verts.new((x - 0.03, y0 - 0.01, z0 - L * 0.8)); bm.faces.new((a, b2, c, d))
        for vv in bm.verts: vv.co -= W('pelvis')
        t = mesh_from_bm('tabard%d' % k, bm, N['pelvis']); set_mat(t, m_cloth); so = t.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.008
    # 盾（左前臂外側）：鳶形盾＋紫色十字紋
    # 解剖修正（ROM 檢查）：盾綁在左前臂外側——盾背貼前臂（前臂躺在盾背平面上）、盾面朝外前；第一版只放在手附近，盾心離前臂軸 14.7 cm、盾面歪 30°
    st = H.strap('l', outward=(1, -0.6, 0))
    shd = empty('shield', N['fore_l'], loc=at('fore_l', st['c'] + st['n'] * (st['r'] + 0.035)))
    sb = prim('cube', 'shieldplate', shd, loc=(0, 0, 0), scale=(0.25, 0.025, 0.37)); set_mat(sb, m_iron)
    deform(sb, lambda v: Vector((v.x * (1 - 0.75 * max(0, -v.z / 0.37) ** 1.6), v.y - 0.05 * (1 - (v.x / 0.25) ** 2), v.z)))
    o = prim('cube', 'shieldrune', shd, loc=(0, -0.08, 0.05), scale=(0.02, 0.01, 0.15)); set_mat(o, m_glow)
    o = prim('cube', 'shieldrune2', shd, loc=(0, -0.08, 0.1), scale=(0.1, 0.01, 0.02)); set_mat(o, m_glow)
    shd.rotation_euler = H.frame_rot(st['n'], (0, 0, 1))   # 區域 −Y（盾面）朝外、長軸朝上
    # 劍（右手）：劍柄在拳頭，劍尖朝前下
    # 解剖修正（ROM 檢查）：握把中心（區域 z −0.04）放在拳心，刃從拇指側伸出、跟前臂延長線夾 20°（錘握斜躺掌心＋腕尺偏；第 2 版 40° 劍太水平、bench 掉分）；
    # 第一版劍柄原點放在手腕和指根中間、方向用世界向量硬給 → 握把離拳心 15 cm，看起來劍從手外面斜伸出去
    gd = H.grip('r', 20); fc = H.fist('r')['c']
    sw = empty('sword', N['fore_r'], loc=at('fore_r', fc + gd * 0.04))
    bl = prim('cube', 'blade', sw, loc=(0, 0, 0.62), scale=(0.035, 0.008, 0.55)); set_mat(bl, m_blade)
    deform(bl, lambda v: Vector((v.x * (1 - 0.85 * max(0, (v.z - 0.35) / 0.2)), v.y * (1 - abs(v.x) / 0.04 * 0.6), v.z)))
    o = prim('cube', 'fuller', sw, loc=(0, -0.009, 0.5), scale=(0.006, 0.002, 0.38)); set_mat(o, m_glow)
    o = prim('cube', 'guard', sw, loc=(0, 0, 0.06), scale=(0.13, 0.025, 0.02)); set_mat(o, m_iron)
    o = prim('cyl', 'grip', sw, loc=(0, 0, -0.04), scale=(0.018, 0.018, 0.08), seg=6); set_mat(o, m_leather)
    o = prim('sphere', 'pommel', sw, loc=(0, 0, -0.14), scale=(0.03, 0.03, 0.03), u=6, v=4); set_mat(o, m_iron)
    sw.rotation_euler = gd.to_track_quat('Z', 'Y').to_euler()
    # 破披風（背後，從肩膀垂到小腿）
    s3 = J('spine_03.tail'); by = H.back(s3.z, 0, 0.1)
    bm = bmesh.new(); Wd, Ht, NX, NZ = 0.5, 1.15, 6, 8
    vs = [[bm.verts.new(((i / NX - 0.5) * Wd * (1 + 0.5 * j / NZ), 0.0, -j / NZ * Ht)) for i in range(NX + 1)] for j in range(NZ + 1)]
    for j in range(NZ):
        for i in range(NX):
            if j == NZ - 1 and H.rnd.random() < 0.35: continue
            bm.faces.new((vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]))
    cape = mesh_from_bm('cape', bm, N['body'], loc=at('body', Vector((0, by + 0.03, s3.z + 0.02))))
    deform(cape, lambda v: Vector((v.x, v.y + 0.05 * math.sin(v.x * 18) + 0.15 * (-v.z), v.z)))
    set_mat(cape, m_cloth); so = cape.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.01
