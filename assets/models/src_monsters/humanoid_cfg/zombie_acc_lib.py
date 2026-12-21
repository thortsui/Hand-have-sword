# zombie_acc_lib.py — 上班族、盔甲衛兵兩種殭屍共用的配件工具（2026-12-21；zombie_office_acc.py／zombie_guard_acc.py 用 exec 載入）
# 想法：衣服和盔甲都是「包著身體的殼」——從外面往骨軸打射線量身體表面半徑，再往外加幾公釐，所以一定貼身、不懸空、也不會跟身體同座標。
# 全部零件標 nodec（工具不減面；減面會把薄殼弄破），面數由每圈的段數決定。單位：公尺、世界座標（擺好姿勢後）。
# 名字 sm_ 開頭＝高／極高畫質做平滑著色（低／中一律每面一色）。
from mathutils.bvhtree import BVHTree
def make_lib(H):
    N = H.node; L = type('L', (), {})(); trees = {}
    def tree(parts):
        k = tuple(parts)
        if k not in trees:
            vs, fs = [], []
            for o in BODY_OBJS:
                if o['part'] not in k: continue
                b = len(vs); vs += [o.matrix_world @ v.co for v in o.data.vertices]; fs += [[b + i for i in p.vertices] for p in o.data.polygons]
            trees[k] = BVHTree.FromPolygons(vs, fs)
        return trees[k]
    def hit(parts, frm, to):
        """從 frm 往 to 打射線，回傳第一個打到的身體表面點（沒打到＝None）"""
        d = to - frm; r = tree(parts).ray_cast(frm, d.normalized(), d.length); return r[0]
    def front(parts, x, z, back=False):
        """(x, z) 這條前後線上身體最前面（back＝最後面）的點"""
        s = 1 if back else -1; return hit(parts, Vector((x, s * 1.5, z)), Vector((x, 0, z)) - Vector((0, s * 1.5, 0)))
    def add(name, node, bm, mat, fix=True):
        if fix: bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        for v in bm.verts: v.co -= W(node)
        o = mesh_from_bm(name, bm, N[node]); set_mat(o, mat); o['nodec'] = 1; return o
    def basis(a, b):
        ax = (b - a).normalized(); f = Vector((0, -1, 0)); f = f - ax * f.dot(ax)
        if f.length < 0.2: f = Vector((0, 0, 1)) - ax * ax.z
        f.normalize(); s = ax.cross(f).normalized()
        if s.x < 0: s = -s
        return f, s
    def shell(name, node, a, b, ts, parts, mat, extra=0.012, N_=10, arc=None, jag=0.0, thick=0.006, rad=None, rmin=0.0, seed=1, bump=None, inner=False, tf=None, rim0=True):
        """包著骨軸 a→b 的殼。ts＝沿軸的位置（0～1）；arc＝(起角, 迄角) 度（0＝正前方、正＝角色左邊），None＝整圈；extra 可以是數字或 fn(t, 角度)；
        jag＝最後一圈參差不齊的長度（破布邊）；rad＝fn(t, 角度) 直接給半徑（不量身體）；bump＝fn(t, 角度) 額外加的半徑；
        inner＝要不要做內側牆：貼身的殼 False（邊緣直接收進身體裡，省三分之一的面、看不到縫），會看到裡面的（下襬、袖口、護頰）True；tf＝fn(t, 角度) 改這個角度的位置（髮際線前高後低）"""
        rs = random.Random(seed); f, s = basis(a, b); ax = b - a; full = arc is None
        A = [math.radians(360 * i / N_) for i in range(N_)] if full else [math.radians(arc[0] + (arc[1] - arc[0]) * i / N_) for i in range(N_ + 1)]
        rows = []
        for ti, t in enumerate(ts):
            row = []
            for i, an in enumerate(A):
                d = f * math.cos(an) + s * math.sin(an); tt = tf(t, an) if tf else t
                if jag and ti == len(ts) - 1: tt += jag * (((0.0 if i % 2 else 1.0) * rs.uniform(0.5, 1.0) + rs.uniform(-0.1, 0.1)) if len(A) <= 14 else (0.45 + 0.35 * math.sin(i * 1.9 + seed) * math.sin(i * 0.63 + seed) + rs.uniform(-0.2, 0.3)))   # 段數多時用不規則的破邊，不要鋸齒狀
                c = a + ax * tt
                if rad: r = rad(t, an)
                else:
                    p = hit(parts, c + d * 0.6, c); r = max(rmin, (p - c).length if p else rmin)
                    r += extra(t, an) if callable(extra) else extra
                if bump: r += bump(t, an)
                row.append((c, d, r))
            rows.append(row)
        if not rad:   # 相鄰取大一點的半徑：殼的平面不會被身體的頂點戳破
            M = len(A)
            for row in rows:
                rr = [q[2] for q in row]
                for i in range(M):
                    nb = [rr[(i + k) % M] if full else rr[max(0, min(M - 1, i + k))] for k in (-1, 0, 1)]
                    row[i] = (row[i][0], row[i][1], max(rr[i], 0.55 * rr[i] + 0.45 * max(nb)))
        bm = bmesh.new()
        O = [[bm.verts.new(c + d * r) for c, d, r in row] for row in rows]; thick = thick if inner else max(thick, 0.03); I = [[bm.verts.new(c + d * max(0.002, r - thick)) for c, d, r in row] for row in rows]
        M = len(A); K = M if full else M - 1; R_ = len(rows)
        for j in range(R_ - 1):
            for i in range(K):
                k = (i + 1) % M; bm.faces.new((O[j][i], O[j][k], O[j + 1][k], O[j + 1][i]))
                if inner: bm.faces.new((I[j][k], I[j][i], I[j + 1][i], I[j + 1][k]))
        for j in ((0, R_ - 1) if rim0 or inner else (R_ - 1,)):   # rim0＝False：上緣被別的零件蓋住，不用封邊（省面）
            for i in range(K): k = (i + 1) % M; bm.faces.new((O[j][i], I[j][i], I[j][k], O[j][k]))
        if not full:
            for i in (0, M - 1):
                for j in range(R_ - 1): bm.faces.new((O[j][i], O[j + 1][i], I[j + 1][i], I[j][i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); bm.faces.ensure_lookup_table(); bm.normal_update()
        if bm.faces[0].normal.dot(rows[0][0][1]) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])   # 沒做內牆的殼不是封閉體 → 用第一個外側面確認朝外
        return add(name, node, bm, mat, fix=False)
    def dome(name, node, c, r, mat, seg=8, rings=3, up=Vector((0, 0, 1)), open_=0.0):
        """半球殼（肩甲、膝甲、頭盔頂）：c 中心、r＝(左右, 前後, 上) 半徑、up＝拱起方向；底面封起來（埋在身體裡）"""
        q = up.normalized().to_track_quat('Z', 'Y'); bm = bmesh.new(); rows = []
        for j in range(rings):
            ph = math.radians(-12 + (90 + 12) * j / rings); rows.append([bm.verts.new(c + q @ Vector((r[0] * math.cos(ph) * math.sin(2 * math.pi * i / seg), -r[1] * math.cos(ph) * math.cos(2 * math.pi * i / seg), r[2] * math.sin(ph)))) for i in range(seg)])
        top = bm.verts.new(c + q @ Vector((0, 0, r[2])))
        for j in range(rings - 1):
            for i in range(seg): k = (i + 1) % seg; bm.faces.new((rows[j][i], rows[j][k], rows[j + 1][k], rows[j + 1][i]))
        for i in range(seg): bm.faces.new((rows[-1][i], rows[-1][(i + 1) % seg], top))
        bm.faces.new(rows[0][::-1]); return add(name, node, bm, mat)
    def strip(name, node, rows, mat, thick=0.008, nrm=Vector((0, -1, 0))):
        """布條、領帶、披風：rows＝[[左…右 的點], …]（每列點數一樣），往 nrm 的反方向加厚度、四周封邊"""
        bm = bmesh.new(); off = -nrm.normalized() * thick; m = len(rows[0]); n = len(rows)
        F = [[bm.verts.new(p) for p in r] for r in rows]; B = [[bm.verts.new(p + off) for p in r] for r in rows]
        for j in range(n - 1):
            for i in range(m - 1): bm.faces.new((F[j][i], F[j][i + 1], F[j + 1][i + 1], F[j + 1][i])); bm.faces.new((B[j][i + 1], B[j][i], B[j + 1][i], B[j + 1][i + 1]))
        for j in (0, n - 1):
            for i in range(m - 1): bm.faces.new((F[j][i], B[j][i], B[j][i + 1], F[j][i + 1]))
        for i in (0, m - 1):
            for j in range(n - 1): bm.faces.new((F[j][i], F[j + 1][i], B[j + 1][i], B[j][i]))
        return add(name, node, bm, mat)
    def disc(name, node, c, d, rx, rz, mat, depth=0.01, seg=6, roll=0.0, x_ax=Vector((1, 0, 0))):
        """貼在表面的扁柱（眼窩、眼睛、嘴、扣環）：朝 d 方向，中心 c 在柱子中間（一半插進去）"""
        d = d.normalized(); x = (x_ax - d * x_ax.dot(d)).normalized(); z = x.cross(d).normalized(); bm = bmesh.new(); R_ = []
        for k in (1, -1): R_.append([bm.verts.new(c + d * depth * 0.5 * k + x * rx * math.cos(roll + 2 * math.pi * i / seg) + z * rz * math.sin(roll + 2 * math.pi * i / seg)) for i in range(seg)])
        bm.faces.new(R_[0]); bm.faces.new(R_[1][::-1])
        for i in range(seg): k = (i + 1) % seg; bm.faces.new((R_[0][i], R_[1][i], R_[1][k], R_[0][k]))
        return add(name, node, bm, mat)
    def spike(bm, p, d, L_, w):
        """頭髮：三角錐，根部插進頭皮 1 公分（加進同一個 bmesh）"""
        d = d.normalized(); s = d.orthogonal().normalized(); t = d.cross(s); b0 = p - d * 0.016
        q = [bm.verts.new(b0 + (s * math.cos(a) + t * math.sin(a)) * w) for a in (0.3, 2.4, 4.5)]; e = bm.verts.new(p + d * L_)
        for i in range(3): bm.faces.new((q[i], q[(i + 1) % 3], e))
        bm.faces.new(q[::-1])
    def child(name, parent, at_):
        """多一個會動的剛體節點（披風、戰裙）：樞紐在 at_（世界座標）"""
        NODE_AT[name] = Vector(at_); N[name] = empty(name, N[parent], loc=tuple(Vector(at_) - W(parent))); return N[name]
    L.hit, L.front, L.add, L.shell, L.dome, L.strip, L.disc, L.spike, L.child = hit, front, add, shell, dome, strip, disc, spike, child
    return L
