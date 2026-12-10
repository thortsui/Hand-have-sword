# 臉部循環 r05：套圖比對用的特徵點（概念圖 ↔ 模型）
# 1) 挑頂點編號（只要跑一次，結果寫進 cfg_01.py 的 face_landmarks）：
#      blender -b src/work/01-hero_body.blend --python src/face_landmarks.py
#    用幾何規則在 MPFB 身體網格上找：眼角、鼻尖、鼻翼、嘴角、唇峰、下唇下緣、下巴底、下顎角、耳朵上下緣、眉毛（照 brow_paint 位置最近的頂點）。
#    MPFB 原本的頂點編號固定（r05 起下顎、下巴加密的新頂點都排在後面），所以編號每一輪都對得到同一個位置。
# 2) 共用函式：ref_to_model()：把 face_loop/ref_landmarks.json 的概念圖像素換成模型座標（公尺），build_body 的 landmark_fit 和 face_eval 都用。
#    換算：正面用瞳距（概念圖兩瞳孔像素距離 ↔ 模型兩眼球中心距離），原點＝兩眼中點；
#          側面用同一個「公釐／像素」比例算不出來（兩張圖裁切不同）→ 側面比例＝側面眼睛到下巴像素 ÷ 正面算出的概念圖眼睛到下巴公釐；原點＝側面瞳孔。
import os, json, math

SRC = os.path.dirname(os.path.abspath(__file__))
FL = os.path.join(os.path.dirname(SRC), "face_loop")


def load_ref():
    with open(os.path.join(FL, "ref_landmarks.json"), encoding="utf-8") as f:
        return json.load(f)


def ref_scales(ref):
    """回傳 (正面 px/mm, 側面 px/mm, 概念圖眼睛到下巴 mm)；需要模型瞳距時另外乘。這裡先用「瞳距＝1 單位」。"""
    fr, sd = ref["front"], ref["side"]
    ipd_px = fr["pupil_L"][0] - fr["pupil_R"][0]
    eye_v = (fr["pupil_L"][1] + fr["pupil_R"][1]) / 2
    ec_ipd = (fr["chin_bottom"][1] - eye_v) / ipd_px                 # 眼睛到下巴（瞳距倍數）
    side_ec_px = sd["chin_bottom"][1] - sd["pupil"][1]
    return ipd_px, side_ec_px / ec_ipd, ec_ipd                       # 正面 px/瞳距、側面 px/瞳距、眼到下巴（瞳距倍數）


def ref_to_model(ref, ipd_m, eye_mid, eye_front_y):
    """概念圖特徵點 → 模型座標。eye_mid＝兩眼球中心中點 (x,y,z)；eye_front_y＝眼球最前面的 y。
    回傳 dict：front 的點 → (x, z)；side 的點 → (y, z)。正面 _R＝角色右＝+X＝畫面左。"""
    fpx, spx, _ = ref_scales(ref)
    fr, sd = ref["front"], ref["side"]
    cu = (fr["pupil_L"][0] + fr["pupil_R"][0]) / 2; cv = (fr["pupil_L"][1] + fr["pupil_R"][1]) / 2
    out = {"front": {}, "side": {}}
    for k, (u, v) in fr.items():
        out["front"][k] = (eye_mid[0] - (u - cu) / fpx * ipd_m, eye_mid[2] - (v - cv) / fpx * ipd_m)
    pu, pv = sd["pupil"]
    for k, (u, v) in sd.items():
        out["side"][k] = (eye_front_y - (u - pu) / spx * ipd_m, eye_mid[2] - (v - pv) / spx * ipd_m)
    return out


def two_point_fit(q1, q2, p1, p2, max_rot=None):
    """臉部循環 r06：側面兩點對齊（r06 鼻根＋下巴底；r07 起瞳孔＋下巴底、max_rot＝旋轉上限，超過就不旋轉、改成兩點中點對齊）。q1、q2＝概念圖像素 (u, v)；p1、p2＝模型 2D (畫面右, 上)（公尺）。
    回傳 (s 像素／公尺, phi 旋轉弧度, pC 畫面中心的模型 2D 座標)：概念圖 (u, -v) = (256, -256) + s·R(phi)·(p − pC)。
    兩點剛好對上（比例＋旋轉＋平移）；phi 就是概念圖頭部相對模型的傾斜。"""
    qa = (q1[0], -q1[1]); qb = (q2[0], -q2[1])
    dq = (qb[0] - qa[0], qb[1] - qa[1]); dp = (p2[0] - p1[0], p2[1] - p1[1])
    s = math.hypot(*dq) / math.hypot(*dp)
    phi = math.atan2(dq[1], dq[0]) - math.atan2(dp[1], dp[0])
    phi = (phi + math.pi) % (2 * math.pi) - math.pi
    two_point_fit.raw_phi = phi
    if max_rot is not None and abs(phi) > max_rot:
        # r07：旋轉超過上限 → 不旋轉；比例照兩點距離，兩點的中點對齊（兩點各差一半）
        phi = 0.0
        qm = ((qa[0] + qb[0]) / 2, (qa[1] + qb[1]) / 2); pm = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
        return s, phi, (pm[0] - (qm[0] - 256) / s, pm[1] - (qm[1] + 256) / s)
    # pC = p1 − R(−phi)·(qa − (256, −256)) / s
    rx, ry = (qa[0] - 256) / s, (qa[1] + 256) / s
    c, sn = math.cos(-phi), math.sin(-phi)
    return s, phi, (p1[0] - (c * rx - sn * ry), p1[1] - (sn * rx + c * ry))


if __name__ == "__main__":
    # ---- 挑頂點編號（在 body.blend 裡跑）----
    import bpy, sys
    sys.path.insert(0, SRC)
    from mathutils import Vector
    from common import load_cfg, brow_shape
    CFG = load_cfg()
    body = bpy.data.objects[CFG["name"] + "_body"]; me = body.data
    eyes = bpy.data.objects[CFG["name"] + "_eyes"].data
    gi = body.vertex_groups["body"].index
    inb = [any(g.group == gi for g in v.groups) for v in me.vertices]
    N0 = 19158                                                      # MPFB 原本的頂點數（之後加密的點編號 ≥ 這個，不拿來當特徵點）
    V = [(i, v.co.copy()) for i, v in enumerate(me.vertices) if inb[i] and i < N0]
    mat = lambda key: {i for i, m in enumerate(me.materials) if m and key in m.name.lower()}
    def mverts(ms):
        s = set()
        for p in me.polygons:
            if p.material_index in ms: s |= set(p.vertices)
        return [(i, me.vertices[i].co.copy()) for i in s if i < N0]
    lips = mverts(mat("lips")); ears = mverts(mat("ear"))
    ev = [v.co for v in eyes.vertices]
    res = {}
    for sg, sfx in ((1, "R"), (-1, "L")):
        ec = [c for c in ev if c.x * sg > 0]; C = sum(ec, Vector()) / len(ec); R = max((c - C).length for c in ec)
        # 眼角：眼球表面外 0～2.5 mm、眼睛高度 ±4 mm、眼球前半的身體頂點裡，最內／最外
        # （眼皮邊緣貼著眼球：離球心 R−0.5～R+1.2 mm、眼睛高度 ±5 mm、球心往前的半邊）
        near = [(i, c) for i, c in V if c.x * sg > 0 and R - 0.0005 < (c - C).length < R + 0.0012 and abs(c.z - C.z) < 0.005 and c.y > C.y - 0.004]
        res["eye_in_" + sfx] = min(near, key=lambda t: abs(t[1].x))[0]
        res["eye_out_" + sfx] = max(near, key=lambda t: abs(t[1].x))[0]
        side = [(i, c) for i, c in lips if c.x * sg > 0]
        res["mouth_" + sfx] = max(side, key=lambda t: abs(t[1].x))[0]
        pk = [(i, c) for i, c in side if 0.0035 < abs(c.x) < 0.0055]
        res["lip_peak_" + sfx] = max(pk, key=lambda t: t[1].z)[0]
        es = [(i, c) for i, c in ears if c.x * sg > 0]
        res["ear_top_" + sfx] = max(es, key=lambda t: t[1].z)[0]
        lobe = min(es, key=lambda t: t[1].z)
        res["ear_bot_" + sfx] = lobe[0]
        # 下顎角：耳垂正下方往前 10 mm、往下 33 mm（jaw_reshape 用的同一點），那附近最外側的皮膚
        gy, gz = lobe[1].y + 0.010, lobe[1].z - 0.033
        gn = [(i, c) for i, c in V if c.x * sg > 0.02 and abs(c.y - gy) < 0.006 and abs(c.z - gz) < 0.006]
        res["gonion_" + sfx] = max(gn, key=lambda t: abs(t[1].x))[0]
        # 鼻翼：鼻尖下 8 mm～上 3 mm、最外側
    mid = [(i, c) for i, c in V if abs(c.x) < 0.002]
    ez = sum(c.z for c in ev) / len(ev)
    nt = max((t for t in mid if ez - 0.08 < t[1].z < ez - 0.01), key=lambda t: t[1].y)
    res["nose_tip"] = nt[0]
    for sg, sfx in ((1, "R"), (-1, "L")):
        al = [(i, c) for i, c in V if c.x * sg > 0 and nt[1].z - 0.008 < c.z < nt[1].z + 0.003 and c.y > nt[1].y - 0.022 and abs(c.x) < 0.028]
        res["ala_" + sfx] = max(al, key=lambda t: abs(t[1].x))[0]
    lc = [(i, c) for i, c in lips if abs(c.x) < 0.0012]
    ym = max(c.y for _, c in lc)
    res["lower_lip"] = min((t for t in lc if t[1].y > ym - 0.006), key=lambda t: t[1].z)[0]
    # 嘴縫中點：中線嘴唇頂點裡、前方 6 mm 內最凹（y 最小）的點
    res["mouth_center"] = min((t for t in lc if t[1].y > ym - 0.006), key=lambda t: t[1].y)[0]
    chin = [t for t in mid if ez - 0.16 < t[1].z < ez - 0.085]
    cf = max(chin, key=lambda t: t[1].y)
    res["chin_front"] = cf[0]
    res["chin_bottom"] = min((t for t in chin if t[1].y > cf[1].y - 0.015), key=lambda t: t[1].z)[0]
    # 眉毛（畫在貼圖上）：眉頭、眉峰（眉身 65% 的上緣）、眉尾 → 皮膚上最近的頂點
    bp = CFG["brow_paint"]
    for sg, sfx in ((1, "R"), (-1, "L")):
        for nm, s_, edge in (("brow_head_", 0.02, 0.0), ("brow_peak_", 0.65, 1.0), ("brow_tail_", 0.98, 0.0)):
            ax = bp["x0"] + (bp["x1"] - bp["x0"]) * s_
            zc, hw, _ = brow_shape(bp, ax, sfx)
            z = ez + zc + hw * edge
            cand = [(i, c) for i, c in V if abs(c.x - sg * ax) < 0.004 and abs(c.z - z) < 0.004]
            ymax = max(c.y for _, c in cand)
            res[nm + sfx] = min((t for t in cand if t[1].y > ymax - 0.006), key=lambda t: (t[1].x - sg * ax) ** 2 + (t[1].z - z) ** 2)[0]
    print("FACE_LANDMARKS =", json.dumps(res, ensure_ascii=False))
    for k, i in res.items():
        c = me.vertices[i].co
        print("  %-14s %6d  (%.4f, %.4f, %.4f)" % (k, i, c.x, c.y, c.z))


def move_to_targets(me, targets, mask=None, log=print):
    """通用：「目標位置 → 平滑衰減移動頂點」。每個目標依序處理：
    idx：特徵點頂點編號；target：(x, y, z)，某軸 None＝那一軸不動；r：衰減半徑（餘弦）；k：只走差距的 k 倍（可給 (kx, ky, kz)）；cap：每軸最多移動（公尺）；
    side：+1／-1＝只動那一側（x 同號，中線 ±1 mm 也算），0＝兩側都動；name：印出用。mask：可動頂點的布林清單（例如只動身體群組）。"""
    from mathutils import Vector
    out = {}
    for t in targets:
        cur = me.vertices[t["idx"]].co.copy()
        d = []
        for a in range(3):
            tv = t["target"][a]
            kk = t.get("k", 1.0); kk = kk[a] if isinstance(kk, (tuple, list)) else kk     # k 可以每軸不同 (kx, ky, kz)
            dv = 0.0 if tv is None else (tv - cur[a]) * kk
            cap = t.get("cap")
            if cap is not None: dv = max(-cap, min(cap, dv))
            d.append(dv)
        D = Vector(d)
        if D.length < 1e-5:
            continue
        r = t["r"]; sg = t.get("side", 0); n = 0
        for i, v in enumerate(me.vertices):
            if mask is not None and not mask[i]: continue
            if sg and v.co.x * sg < -0.001: continue
            dist = (v.co - cur).length
            if dist >= r: continue
            w = 0.5 + 0.5 * math.cos(math.pi * dist / r)
            v.co += D * w; n += 1
        out[t.get("name", str(t["idx"]))] = (D * 1000, n)
        log("  套圖對齊 %-12s 移動 (%+.1f, %+.1f, %+.1f) mm、半徑 %.0f mm、%d 點" % (t.get("name", t["idx"]), D.x * 1000, D.y * 1000, D.z * 1000, r * 1000, n))
    return out
