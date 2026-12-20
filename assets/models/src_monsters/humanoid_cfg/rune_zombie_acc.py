# rune_zombie_acc.py — 魔紋石污染的石化殭屍的配件（2026-12-20，殭屍模式；使用者選的設計 B：docs/experiments/zombie_model/concept/B_runestone_petrified.png）
# 身體本身（便服、皮膚、右半邊的石化色塊）在 rune_zombie.json 的 zones 上色；這裡加：
#   1. 岩塊（凸包多面體，一半插進身體＝不懸空）：右前臂＋手包成粗大的石拳（越靠手越大）、右上臂、右肩／右胸／右背的石殼、右臉、左大腿一塊、右小腿一塊
#   2. 符文裂縫 rune_crack_<節點>：沿岩塊的稜線、和身體石化區的表面走的細條（寬 1～1.8 公分），淡紫色自發光 → 遊戲裡發光；
#      「細細的光絲、不要糊成一片」（使用者特效規則）→ 只做細條、不做光暈面片。nodec＝不讓工具減面（減了會斷）。
# 刻意不對稱（特殊設計，json 的 special 欄位有寫）：岩塊、裂縫只在右半邊（＋左大腿一塊）；身體本身照工具左右鏡像。
# 畫質旋鈕（rune_zombie_build.py 依等級寫進設定檔的 rz 欄位）：n_rock 岩塊數倍率、pts 每塊岩石的點數（面數）、crack 裂縫條數倍率、cw 裂縫寬（公尺）、body_crack 身體表面裂縫條數
# 執行方式同其他 *_acc.py：humanoid_from_body.py 讀到設定檔 acc 欄位時在自己的命名空間 exec、呼叫 build(H)。
def build(H):
    J, at, N, rnd = H.J, H.at, H.node, H.rnd
    RZ = dict(n_rock=1.0, pts=12, crack=1.0, cw=0.012, body_crack=6); RZ.update(H.cfg.get('rz', {}))
    m_rock = ramp_mat('rz_rock', [(0.0, (0.26, 0.25, 0.28)), (0.5, (0.4, 0.39, 0.42)), (1.0, (0.55, 0.53, 0.55))], scale=7, rough=0.95)
    m_rune = ramp_mat('rz_rune', [(0.0, (0.62, 0.38, 0.95)), (1.0, (0.82, 0.62, 1.0))], scale=4, rough=0.4, emit=((0.7, 0.45, 1.0), 2.2))
    CR = {}   # 節點 → 這個節點底下所有裂縫細條的 bmesh（最後每個節點合成一個物件）
    def crack_bm(node):
        if node not in CR: CR[node] = bmesh.new()
        return CR[node]
    def seg(node, a, b, out, w=None):
        """一段裂縫細條：a→b（世界座標），往 out 方向（岩面外側）推出寬度的 35%（一半插在岩面裡，看起來是從縫裡透出來）"""
        w = w or RZ['cw']; d = b - a; L = d.length
        if L < 1e-4: return
        ax = d / L; o = out - ax * out.dot(ax)
        if o.length < 1e-6: o = ax.orthogonal()
        o.normalize(); s = ax.cross(o).normalized()
        c = (a + b) / 2 + o * (w * 0.35) - W(node); hl = L / 2 + w * 0.3; hw = w / 2; ht = w * 0.35
        bm = crack_bm(node); vs = []
        for i in (-1, 1):
            for j in (-1, 1):
                for k in (-1, 1): vs.append(bm.verts.new(c + ax * (i * hl) + s * (j * hw) + o * (k * ht)))
        for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)): bm.faces.new([vs[i] for i in f])
    nrock = [0]
    def rock(node, cw, r, squash=(1, 1, 1), crack_n=2):
        """一塊岩石：中心 cw（世界座標，放在身體表面上＝一半插進去）、半徑 r；凸包多面體、平面著色；沿稜線走 crack_n 段裂縫"""
        nrock[0] += 1; rs = random.Random(rnd.random()); bm = bmesh.new(); n = max(6, int(RZ['pts']))
        for _ in range(n):
            while True:
                v = Vector((rs.uniform(-1, 1), rs.uniform(-1, 1), rs.uniform(-1, 1)))
                if 0.2 < v.length <= 1: break
            v = v.normalized() * (0.75 + 0.25 * rs.random())
            bm.verts.new((v.x * r * squash[0], v.y * r * squash[1], v.z * r * squash[2]))
        bmesh.ops.convex_hull(bm, input=bm.verts)
        bm.verts.ensure_lookup_table(); bm.edges.ensure_lookup_table()
        loc = cw - W(node)
        # 裂縫：從隨機頂點沿稜線走 crack_n 段（世界座標），往外推＝頂點相對岩石中心的方向
        k = int(round(crack_n * RZ['crack']))
        if k > 0 and len(bm.verts) > 3:
            v = bm.verts[rs.randrange(len(bm.verts))]; seen = {v.index}
            for _ in range(k):
                nb = [e.other_vert(v) for e in v.link_edges if e.other_vert(v).index not in seen]
                if not nb: break
                u = nb[rs.randrange(len(nb))]; seen.add(u.index)
                a, b = cw + v.co, cw + u.co; seg(node, a, b, ((a + b) / 2 - cw))
                v = u
        o = mesh_from_bm('rz_rock%02d' % nrock[0], bm, N[node], loc)
        for p in o.data.polygons: p.use_smooth = False
        set_mat(o, m_rock); return o
    def nrep(n): return max(1, int(round(n * RZ['n_rock'])))
    # ---- 1. 右前臂＋手：石拳（越靠手越大；岩塊中心在骨軸外 55% 半徑處 → 一半插進手臂）----
    el, wr, mc = J('lowerarm_r'), J('hand_r'), J('middle_01_r.tail') if 'middle_01_r' in PB else J('hand_r.tail')
    n = nrep(7)
    for i in range(n):
        t = (i + 0.5) / n; p = el.lerp(mc, t ** 0.8); ax = (mc - el).normalized()
        a = rnd.uniform(0, 2 * math.pi); side = ax.orthogonal().normalized(); side2 = ax.cross(side)
        r = 0.06 + 0.06 * t; off = (side * math.cos(a) + side2 * math.sin(a)) * r * 0.5
        rock('fore_r', p + off, r, (1.0, 1.15, 0.9), crack_n=3)
    rock('fore_r', mc + (mc - wr).normalized() * 0.01, 0.115, (1.15, 1.0, 0.9), crack_n=4)   # 拳頭本體（包住手指）
    # ---- 2. 右上臂 ----
    sh, eb = J('upperarm_r'), J('lowerarm_r')
    for i in range(nrep(4)):
        t = (i + 0.5) / nrep(4); p = sh.lerp(eb, t); ax = (eb - sh).normalized(); a = rnd.uniform(0, 2 * math.pi)
        s1 = ax.orthogonal().normalized(); s2 = ax.cross(s1); rock('arm_r', p + (s1 * math.cos(a) + s2 * math.sin(a)) * 0.035, 0.065, crack_n=2)
    # ---- 3. 右肩、右胸、右背石殼（貼身體表面）----
    s3 = J('spine_03')
    rock('body', sh + Vector((0.01, 0.0, 0.05)), 0.095, (1.1, 1.0, 0.75), crack_n=3)
    for i in range(nrep(3)):
        z = s3.z + 0.08 - i * 0.09; x = -0.07 - rnd.uniform(0, 0.08); fy = H.front(z, x, 0.05, 'torso')
        rock('body', Vector((x, fy + 0.005, z)), 0.045 + rnd.uniform(0, 0.02), (1.0, 0.6, 1.0), crack_n=2)
    for i in range(nrep(2)):
        z = s3.z + 0.05 - i * 0.12; x = -0.06 - rnd.uniform(0, 0.07); by = H.back(z, x, 0.05, 'torso')
        rock('body', Vector((x, by - 0.005, z)), 0.05 + rnd.uniform(0, 0.02), (1.0, 0.6, 1.0), crack_n=2)
    # ---- 4. 右臉（太陽穴到顴骨）----
    re_ = J('r-eye'); rock('head', Vector((re_.x - 0.045, re_.y + 0.035, re_.z + 0.01)), 0.032, (0.7, 1.0, 1.0), crack_n=2)
    # ---- 5. 左大腿前面、右小腿 ----
    th = J('thigh_l'); kn = J('calf_l'); p = th.lerp(kn, 0.55); fy = H.front(p.z, p.x, 0.05, 'thigh_l')
    rock('leg_l', Vector((p.x + 0.02, fy + 0.008, p.z)), 0.045, (1.0, 0.6, 1.2), crack_n=2)
    kr, ar = J('calf_r'), J('foot_r'); p = kr.lerp(ar, 0.45); fy = H.front(p.z, p.x, 0.05, 'calf_r')
    rock('shin_r', Vector((p.x - 0.01, fy + 0.008, p.z)), 0.04, (1.0, 0.6, 1.2), crack_n=2)
    # ---- 6. 身體石化區表面的裂縫（沿表面頂點走，往外推 3 毫米）：右胸、右上臂、右前臂 ----
    PN = {'torso': 'body', 'upper_r': 'arm_r', 'lower_r': 'fore_r', 'head': 'head'}
    pool = {pt: [v for v, p in BV if p == pt and (pt != 'torso' or v.x < -0.03) and (pt != 'head' or v.x < -0.04)] for pt in PN}
    def axis_c(pt, v):
        a, b = {'torso': (J('spine_01'), J('neck_01')), 'upper_r': (J('upperarm_r'), J('lowerarm_r')), 'lower_r': (J('lowerarm_r'), J('hand_r')), 'head': (J('head'), J('head.tail'))}[pt]
        d = b - a; t = max(0, min(1, (v - a).dot(d) / d.length_squared)); return a + d * t
    nb_ = int(round(RZ['body_crack']))
    for c in range(nb_):
        pt = ('torso', 'upper_r', 'lower_r', 'torso', 'head')[c % 5]; pl = pool[pt]
        if len(pl) < 4: continue
        v = pl[rnd.randrange(len(pl))]; prev = None; steps = 3 + rnd.randrange(3)
        for _ in range(steps):
            cand = [u for u in pl if 0.02 < (u - v).length < 0.06 and (prev is None or (u - v).dot(v - prev) > 0)]
            if not cand: break
            u = cand[rnd.randrange(len(cand))]
            seg(PN[pt], v, u, ((v + u) / 2 - axis_c(pt, (v + u) / 2)), RZ['cw'] * 0.8)
            prev, v = v, u
    for node, bm in CR.items():
        o = mesh_from_bm('rune_crack_' + node, bm, N[node])
        for p in o.data.polygons: p.use_smooth = False
        set_mat(o, m_rune); o['nodec'] = 1
