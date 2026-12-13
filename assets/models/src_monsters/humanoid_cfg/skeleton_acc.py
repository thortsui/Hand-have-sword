# skeleton_acc.py — 骷髏士兵的配件（2026-12-13，body-preset 實驗；從 build_skeleton.py 搬來，位置改成對齊 MPFB 身體的關節）
# 配件：肋骨 8 根＋胸骨、髂骨、紅眼（發光）、破鐵盔、牙齒、破腰布 3 片、鏽劍（右手）、破圓盾（左前臂）。
# 失敗過的做法：
#   - 盾的缺口：照舊版刪頂點，連圓柱的 n 邊形蓋子一起刪掉，盾只剩一圈邊 → 改成把兩個角的頂點往內縮 20%。
#   - 劍的方向：第一版用歐拉角猜，劍貼著腿往下，跟概念圖不像（bench 剪影差）→ 改成用方向向量 to_track_quat 對準「右外側前下」。
#   - 頭：MPFB 的臉在低面數下還是人臉（像乾屍頭），概念圖是光滑頭骨；只能靠設定檔的暗色眼窩／鼻孔／嘴分區＋這裡的牙齒補。
#     頭盔第一版太高像一頂斗笠，後來壓低、縮小只蓋頭頂。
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
    m_bone = ramp_mat('sk_bone', [(0.0, (0.42, 0.38, 0.3)), (0.6, (0.6, 0.56, 0.46)), (1.0, (0.74, 0.7, 0.6))], scale=7, rough=0.8)
    m_dark = ramp_mat('sk_dark', [(0.0, (0.03, 0.025, 0.025)), (1.0, (0.07, 0.06, 0.06))], scale=6, rough=0.9)
    m_rust = ramp_mat('sk_rust', [(0.0, (0.16, 0.09, 0.05)), (0.6, (0.26, 0.17, 0.11)), (1.0, (0.36, 0.33, 0.3))], scale=9, rough=0.6, metal=0.6)
    m_wood = ramp_mat('sk_wood', [(0.0, (0.14, 0.1, 0.07)), (1.0, (0.26, 0.19, 0.13))], scale=8, rough=0.85)
    m_cloth = ramp_mat('sk_cloth', [(0.0, (0.16, 0.05, 0.05)), (1.0, (0.28, 0.1, 0.08))], scale=8, rough=0.95)
    m_eye = ramp_mat('sk_eye', [(0.0, (0.7, 0.12, 0.08)), (1.0, (0.9, 0.25, 0.12))], scale=3, rough=0.3, emit=((0.9, 0.15, 0.08), 2.5))
    def bone(name, parent, node, a, b, r, sides=5, mat=None, r2=0.8):
        """從世界座標 a 到 b 的稜柱骨頭（半徑 r 公尺、sides 邊、尾端收成 r2 倍），掛在 parent 底下；node＝parent 對應的身體節點名（換算區域座標用）。"""
        a = Vector(a); b = Vector(b); d = b - a; L = d.length
        o = prim('cyl', name, parent, loc=at(node, a), scale=(r, r, L / 2), offset=(0, 0, L / 2), seg=sides, r2=r2)
        o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler(); set_mat(o, mat or m_bone); return o
    # 肋骨：脊椎（spine_02～spine_03）往外、往前彎的兩段骨頭，左右各 4 根
    s2, s3, cl = J('spine_02'), J('spine_03.tail'), J('clavicle_l')
    back_y = s2.y + 0.02
    for k in range(4):
        z = s2.z + (cl.z - 0.05 - s2.z) * (k / 3.0); w = 0.13 - abs(k - 1.8) * 0.012
        for s in (-1, 1):
            nm = 'l' if s > 0 else 'r'
            bone('rib%d%s' % (k, nm), N['body'], 'body', (0, back_y, z), (s * w, back_y - 0.07, z - 0.02), 0.014, 4)
            bone('ribf%d%s' % (k, nm), N['body'], 'body', (s * w, back_y - 0.07, z - 0.02), (s * 0.025, back_y - 0.15, z - 0.045), 0.012, 4)
    bone('sternum', N['body'], 'body', (0, back_y - 0.155, s2.z - 0.01), (0, back_y - 0.15, cl.z - 0.06), 0.018, 4)
    # 骨盆：一片髂骨（前後扁的寬方塊）
    pv = J('pelvis'); o = prim('cube', 'pelvisbone', N['pelvis'], loc=at('pelvis', pv + Vector((0, 0, 0.03))), scale=(0.12, 0.05, 0.05)); set_mat(o, m_bone)
    # 眼睛（暗紅微光）
    for nm, a in (('l', 'l-eye'), ('r', 'r-eye')):
        e = J(a) + Vector((0, -0.012, 0)); o = prim('ico', 'eye_' + nm, N['head'], loc=at('head', e), scale=(0.011, 0.007, 0.011), sub=0); set_mat(o, m_eye)
    # 破鐵盔：只蓋頭頂、缺一角
    ht = J('head_top'); hc = J('head')
    hl = prim('ico', 'helm', N['head'], loc=at('head', Vector((0, (hc.y + ht.y) / 2 + 0.01, ht.z - 0.075))), scale=(0.112, 0.124, 0.085), sub=2); set_mat(hl, m_rust)
    bmh = bmesh.new(); bmh.from_mesh(hl.data); [bmh.verts.remove(v) for v in list(bmh.verts) if v.co.z < -0.012 or (v.co.x > 0.06 and v.co.y < -0.02 and v.co.z < 0.05)]; bmh.to_mesh(hl.data); bmh.free()
    # 牙齒（嘴的高度一排小方塊）
    mo = J('mouth')
    for k in range(6):
        t = prim('cube', 'tooth%d' % k, N['head'], loc=at('head', Vector(((k - 2.5) * 0.011, H.front(mo.z, (k - 2.5) * 0.011, 0.02, 'head') - 0.002, mo.z))), scale=(0.0045, 0.004, 0.008)); set_mat(t, m_bone)
    # 破腰布（三片）
    for k, (x, L) in enumerate(((-0.08, 0.28), (0.0, 0.36), (0.08, 0.24))):
        y0 = pv.y - 0.07; z0 = pv.z + 0.02
        bm = bmesh.new(); vs = [bm.verts.new(p) for p in ((x - 0.05, y0, z0), (x + 0.05, y0, z0), (x + 0.035, y0 - 0.015, z0 - L), (x - 0.03, y0 - 0.01, z0 - L * 0.8))]; bm.faces.new(vs)
        for v in bm.verts: v.co -= W('pelvis')
        t = mesh_from_bm('rag%d' % k, bm, N['pelvis']); set_mat(t, m_cloth); so = t.modifiers.new('sol', 'SOLIDIFY'); so.thickness = 0.008
    # 鏽劍（右手）：劍柄在手掌中心，劍尖朝前下
    # 解剖修正（ROM 檢查）：握把中心（區域 z −0.01）放在拳心、刃從拇指側沿前臂延長線偏 20° 伸出（第一版握把離拳心 9.4 cm）
    gd = H.grip('r', 20); fc = H.fist('r')['c']
    sw = empty('sword', N['fore_r'], loc=at('fore_r', fc + gd * 0.01))
    bl = prim('cube', 'blade', sw, loc=(0, 0, 0.36), scale=(0.026, 0.006, 0.3)); set_mat(bl, m_rust)
    deform(bl, lambda v: Vector((v.x * (1 - 0.9 * max(0, (v.z - 0.18) / 0.12)), v.y, v.z)))
    g = prim('cube', 'guard', sw, loc=(0, 0, 0.05), scale=(0.07, 0.014, 0.012)); set_mat(g, m_rust)
    gr = prim('cyl', 'grip', sw, loc=(0, 0, -0.01), scale=(0.013, 0.013, 0.05), seg=5); set_mat(gr, m_wood)
    sw.rotation_euler = gd.to_track_quat('Z', 'Y').to_euler()
    # 破圓盾綁在左前臂外側（解剖修正：第一版盾面跟前臂只差 19.5°＝前臂插進盾面）；盾面（區域 −Y）朝外前
    st = H.strap('l', outward=(1, -0.6, 0))
    sh = empty('shield', N['fore_l'], loc=at('fore_l', st['c'] + st['n'] * (st['r'] + 0.03)))
    sh.rotation_euler = H.frame_rot(st['n'], (0, 0, 1))
    sp = prim('cyl', 'shieldplate', sh, loc=(0, 0, 0), rot=(math.radians(90), 0, 0), scale=(0.24, 0.24, 0.016), seg=8); set_mat(sp, m_wood)
    bms = bmesh.new(); bms.from_mesh(sp.data); vs = sorted(bms.verts, key=lambda v: -(v.co.x + v.co.y))[:4]
    for v in vs: v.co.x *= 0.8; v.co.y *= 0.8   # 缺一角
    bmesh.ops.triangulate(bms, faces=bms.faces[:]); bms.to_mesh(sp.data); bms.free()
    ub = prim('ico', 'shieldboss', sh, loc=(0, -0.025, 0), scale=(0.045, 0.03, 0.045), sub=1); set_mat(ub, m_rust)
