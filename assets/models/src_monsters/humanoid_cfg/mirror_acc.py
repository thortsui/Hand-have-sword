# mirror_acc.py — 鏡面魔像的配件（2026-12-13，body-preset 實驗；六角鏡片從 build_mirror2.py 的 lens() 搬來，貼在 MPFB 身體表面）
# 身體在設定檔裡上黑曜石色；這裡加 13 片六角鏡片（胸、腹、肩、上臂、前臂、大腿、小腿、臉）＋光縫眼 eye（發光）。
# 鏡片名字一定要 mirror_ 開頭：glbmon 會把它換成金屬反光材質、被同屬性打時染色（setTint），而且不會跟別的零件合併。
# 已知問題：鏡片在遊戲裡比概念圖小、不明顯；分數只 +1.7（61.7→63.4），建議給使用者看圖再決定要不要換。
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
    m_mir = ramp_mat('mr2_mir', [(0.0, (0.5, 0.55, 0.62)), (1.0, (0.66, 0.7, 0.78))], scale=3, rough=0.08, metal=1.0)
    m_eye = ramp_mat('mr2_eye', [(0.0, (0.6, 0.8, 0.95)), (1.0, (0.85, 0.95, 1.0))], scale=3, rough=0.2, emit=((0.6, 0.85, 1.0), 4))
    def lens(name, node, world, w, h, out=(0, -1, 0), spin=0.0):
        """六角鏡片：寬 w、高 h（公尺）、厚 2 cm，中心放在世界座標 world、正面朝 out 方向，spin＝再繞 Y 轉（弧度）；掛在節點 node 底下。"""
        bm = bmesh.new(); pts = [(math.cos(a) * w, math.sin(a) * h) for a in [i / 6 * math.tau + math.pi / 6 for i in range(6)]]
        vs = [bm.verts.new((x, 0, z)) for x, z in pts]; f = bm.faces.new(vs)
        r = bmesh.ops.extrude_face_region(bm, geom=[f]); [setattr(v, 'co', v.co + Vector((0, 0.02, 0))) for v in r['geom'] if isinstance(v, bmesh.types.BMVert)]
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        q = Vector((0, -1, 0)).rotation_difference(Vector(out).normalized()).to_euler()
        o = mesh_from_bm(name, bm, N[node], at(node, world), (q.x, q.y + spin, q.z)); set_mat(o, m_mir); return o
    s3 = J('spine_03'); s1 = J('spine_01')
    cz = (s3.z + J('neck_01').z) / 2 - 0.02
    lens('mirror_chest', 'body', Vector((0, H.front(cz, 0, 0.1) - 0.005, cz)), 0.17, 0.17)
    bz = s1.z + 0.12
    lens('mirror_belly', 'body', Vector((0, H.front(bz, 0, 0.08) - 0.005, bz)), 0.1, 0.09)
    for s, sg in (('l', 1), ('r', -1)):
        sh = J('upperarm_' + s)
        lens('mirror_sh_' + s, 'arm_' + s, sh + Vector((sg * 0.09, -0.02, 0.07)), 0.09, 0.08, out=(sg * 0.8, -0.3, 0.5))
        ua = (J('upperarm_' + s) + J('lowerarm_' + s)) / 2
        lens('mirror_ua_' + s, 'arm_' + s, ua + Vector((sg * 0.07, -0.01, 0)), 0.05, 0.1, out=(sg, -0.25, 0))
        fa = J('lowerarm_' + s) * 0.55 + J('hand_' + s) * 0.45
        lens('mirror_arm_' + s, 'fore_' + s, fa + Vector((sg * 0.06, -0.04, 0)), 0.055, 0.12, out=(sg * 0.7, -0.7, 0))
        th = J('thigh_' + s) * 0.5 + J('calf_' + s) * 0.5
        lens('mirror_th_' + s, 'leg_' + s, Vector((th.x, H.front(th.z, th.x, 0.06) - 0.005, th.z)), 0.065, 0.11)
        cf = J('calf_' + s) * 0.55 + J('foot_' + s) * 0.45
        lens('mirror_shin_' + s, 'shin_' + s, Vector((cf.x, H.front(cf.z, cf.x, 0.06) - 0.005, cf.z)), 0.05, 0.1)
    # 臉：一片小鏡面＋光縫眼
    ey = J('l-eye'); fy = H.front(ey.z, 0, 0.06, 'head')
    e = prim('cube', 'eye', N['head'], loc=at('head', Vector((0, fy - 0.012, ey.z))), scale=(0.06, 0.01, 0.012)); set_mat(e, m_eye)
    lens('mirror_face', 'head', Vector((0, fy - 0.004, ey.z - 0.07)), 0.055, 0.05)
