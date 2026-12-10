# 第 6 步：關鍵影格動畫（每個動作一個 Action）
# 執行：blender -b work/01-hero_mat.blend --python animate.py
# 輸出：src/work/01-hero_anim.blend
#
# 走路方式：walk / walk_happy 為「原地踏步」（Root 不動），支撐腳以 1.3 m/s 往後移，
#   遊戲把角色以 1.3 m/s 往前推就不會滑步。enter 是「根骨往前移」（Root 骨頭帶位移），
#   遊戲播 enter 時不要再額外移動物件。
import bpy, os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import *
from mathutils import Vector, Quaternion, Matrix, Euler

CFG = load_cfg()
OUT = work(CFG, "anim")
NAME = CFG["name"]
FPS = 30
SPEED = CFG.get("walk_speed", 1.3)
WALK_N = CFG.get("walk_frames", 26)            # 一個步態週期的格數
GAIT_FRONT = CFG.get("gait_front", 0.22)
POST = CFG.get("posture", {})                   # 體態：spine＝脊椎前彎（度，分到三節）、neck／head＝抬頭補償
ARM_L = CFG.get("arm_amp_l", 1.0)               # 左手擺動比例（拿東西時變小）
GRIP_L = CFG.get("grip_l", None)                # 左手握東西：手指彎曲角度
sc = bpy.context.scene
sc.render.fps = FPS
rig = bpy.data.objects[NAME + "_rig"]
P = rig.pose.bones
for pb in P:
    pb.rotation_mode = "QUATERNION"
# 製作時先關掉網格變形，加快
mods = [m for o in rig.children for m in o.modifiers if m.type == "ARMATURE"]
for m in mods:
    m.show_viewport = False

R = lambda n: rig.data.bones[n]
L_TH = (R("thigh_l").tail_local - R("thigh_l").head_local).length
L_CA = (R("calf_l").tail_local - R("calf_l").head_local).length
ANKLE0 = {s: R("foot_" + s).head_local.copy() for s in "lr"}
BALL0 = {s: R("ball_" + s).head_local.copy() for s in "lr"}
HEEL_TO_ANKLE = Vector((0, 0.052, ANKLE0["l"].z))          # 腳跟 → 腳踝（腳平放）
HEEL_TO_BALL = Vector((0, BALL0["l"].y - ANKLE0["l"].y + 0.052, BALL0["l"].z))
FINGERS = [b.name for b in rig.data.bones if any(k in b.name for k in ("index", "middle", "ring_", "pinky"))]
THUMBS = [b.name for b in rig.data.bones if "thumb" in b.name]
CHAINS = sorted({b.name.rsplit("_", 1)[0] for b in rig.data.bones if b.name.startswith("cloth_")})


def upd():
    bpy.context.view_layer.update()


def reset():
    for pb in P:
        pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)


def rx(d): return Quaternion((1, 0, 0), math.radians(d))
def ry(d): return Quaternion((0, 1, 0), math.radians(d))
def rz(d): return Quaternion((0, 0, 1), math.radians(d))
def eul(x=0, y=0, z=0): return rz(z) @ ry(y) @ rx(x)


def set_rot(name, q):
    """q：以骨架空間軸表示的旋轉（相對父骨頭）。"""
    M = R(name).matrix_local.to_3x3()
    P[name].rotation_quaternion = (M.inverted() @ q.to_matrix() @ M).to_quaternion()


def set_loc(name, v):
    P[name].location = R(name).matrix_local.to_3x3().inverted() @ v


def aim(name, d, twist=0.0):
    """讓骨頭（骨架空間）指向 d。"""
    pb = P[name]; b = pb.bone
    if b.parent:
        base = pb.parent.matrix @ (b.parent.matrix_local.inverted() @ b.matrix_local)
    else:
        base = b.matrix_local.copy()
    B = base.to_3x3()
    y0 = B.col[1].normalized()
    q = y0.rotation_difference(d.normalized())
    if twist:
        q = Quaternion(d.normalized(), math.radians(twist)) @ q
    pb.rotation_quaternion = (B.inverted() @ q.to_matrix() @ B).to_quaternion()
    upd()


def leg_ik(s, ankle, foot_pitch, toe_bend=0.0, knee_out=0.15):
    H = P["thigh_" + s].head.copy()
    d = ankle - H; D = min(d.length, L_TH + L_CA - 1e-4)
    dn = d.normalized()
    a = (L_TH ** 2 - L_CA ** 2 + D ** 2) / (2 * D); h = math.sqrt(max(0.0, L_TH ** 2 - a * a))
    pole = Vector(((-1 if s == "l" else 1) * knee_out, 1, 0))
    pp = (pole - dn * pole.dot(dn)).normalized()
    K = H + dn * a + pp * h
    aim("thigh_" + s, K - H)
    aim("calf_" + s, (H + dn * D) - K)
    fd = BALL0[s] - ANKLE0[s]
    fd = rx(foot_pitch) @ fd
    aim("foot_" + s, fd)
    set_rot("ball_" + s, rx(toe_bend)); upd()


def fingers(curl=15, thumb=10, spread=0):
    for n in FINGERS:
        k = 1.0 if n.endswith(("_01_l", "_01_r")) else 1.2
        c = GRIP_L if (GRIP_L is not None and n.endswith("_l")) else curl
        P[n].rotation_quaternion = Quaternion((1, 0, 0), math.radians(c * k))
    for n in THUMBS:
        P[n].rotation_quaternion = Quaternion((1, 0, 0), math.radians(thumb))


def arm(s, up_dir, lo_dir, twist_up=0.0, twist_lo=0.0, hand=Quaternion()):
    aim("upperarm_" + s, up_dir, twist_up)
    aim("lowerarm_" + s, lo_dir, twist_lo)
    set_rot("hand_" + s, hand); upd()


def sgn(s): return -1 if s == "l" else 1       # 角色左邊 = -X


def body(pelvis_off=Vector(), pelvis_q=Quaternion(), spine=(0, 0, 0), neck=Quaternion(), head=Quaternion(), root=Vector()):
    set_loc("Root", root)
    set_loc("pelvis", pelvis_off)
    set_rot("pelvis", pelvis_q)
    st = POST.get("spine", 0.0)
    for k, (n, q) in enumerate(zip(("spine_01", "spine_02", "spine_03"), spine)):
        q = q if isinstance(q, Quaternion) else Quaternion()
        if st:
            q = rx(-st * (0.2, 0.35, 0.45)[k]) @ q
        set_rot(n, q)
    if POST.get("neck"):
        neck = rx(POST["neck"]) @ neck
    if POST.get("head"):
        head = rx(POST["head"]) @ head
    set_rot("neck_01", neck); set_rot("head", head)
    upd()


def chains(t, swing=None, amp=1.0):
    """布料骨頭鏈：輕微跟隨擺動（遊戲裡另外疊彈簧物理）。swing: {鏈名: 角度}"""
    swing = swing or {}
    for c in CHAINS:
        bones = sorted([b.name for b in rig.data.bones if b.name.startswith(c + "_")], key=lambda x: int(x.rsplit("_", 1)[1]))
        base = swing.get(c, 0.0)
        for i, b in enumerate(bones):
            lag = amp * 1.5 * math.sin(2 * math.pi * t * 0.9 - i * 0.7 + sum(map(ord, c)) % 7)
            set_rot(b, rx(base * (0.6 if i == 0 else 0.25) + lag * (0.3 + 0.2 * i)))
    upd()


def key_all(f):
    for pb in P:
        pb.keyframe_insert("rotation_quaternion", frame=f, group=pb.name)
    for n in ("Root", "pelvis"):
        P[n].keyframe_insert("location", frame=f, group=n)


def new_action(name):
    reset()
    act = bpy.data.actions.new(name)
    rig.animation_data_create(); rig.animation_data.action = act
    act.use_fake_user = True
    return act


def finish(act, loop):
    for fc in act.fcurves:
        for k in fc.keyframe_points:
            k.interpolation = "LINEAR"
    tr = rig.animation_data.nla_tracks.new(); tr.name = act.name
    st = tr.strips.new(act.name, int(act.frame_range[0]), act)
    tr.mute = True
    rig.animation_data.action = None
    print("動作", act.name, "影格", act.frame_range[:], "秒數 %.2f" % ((act.frame_range[1] - act.frame_range[0]) / FPS), "循環" if loop else "不循環")


# 站姿：手放下
REST_ARM = {s: (Vector((sgn(s) * 0.16, -0.02, -1)), Vector((sgn(s) * 0.06, 0.22, -1))) for s in "lr"}
FOOT_X = {"l": -0.105, "r": 0.105}


# ===================== 步態產生器 =====================
def gait(q, stride, S=0.655, front=0.24, lift=0.09):
    """單腳步態：q∈[0,1)。回傳 (腳踝相對身體 y, 腳踝 z, 腳掌俯仰, 腳趾彎)。"""
    back_heel = front - S * stride
    if q < S:
        u = q / S
        heel_y = front - q * stride
        if u < 0.12:
            pitch = 15 * (1 - u / 0.12)
            pivot = Vector((0, heel_y, 0)); off = HEEL_TO_ANKLE
        elif u < 0.6:
            pitch = 0; pivot = Vector((0, heel_y, 0)); off = HEEL_TO_ANKLE
        else:
            k = (u - 0.6) / 0.4
            pitch = -42 * (k * k * (3 - 2 * k)) ** 1.2
            pivot = Vector((0, heel_y + HEEL_TO_BALL.y, HEEL_TO_BALL.z))
            off = HEEL_TO_ANKLE - HEEL_TO_BALL
        a = pivot + rx(pitch) @ off
        toe = -pitch * 0.85 if pitch < 0 else 0
        return a.y, a.z, pitch, toe
    k = (q - S) / (1 - S)
    e = k * k * (3 - 2 * k)
    p0 = Vector((0, back_heel + HEEL_TO_BALL.y, HEEL_TO_BALL.z)) + rx(-42) @ (HEEL_TO_ANKLE - HEEL_TO_BALL)
    p1 = Vector((0, front, 0)) + rx(15) @ HEEL_TO_ANKLE
    y = p0.y + (p1.y - p0.y) * e
    z = p0.z + (p1.z - p0.z) * e + lift * math.sin(math.pi * k) ** 1.3
    pitch = -42 + 57 * (k ** 0.8)
    return y, z, pitch, max(0.0, 20 * (1 - k * 3))


def walk_pose(phase, stride, ground_y=0.0, root_y=0.0, happy=False, t=0.0, arm_amp=None):
    """phase：步態週期（0..1 循環）。腳踝位置 = 身體 + gait。"""
    bob_amp = 0.022 if happy else 0.012
    pel_z = -0.028 + bob_amp * math.cos(4 * math.pi * phase)
    if happy:
        pel_z += 0.012 * max(0.0, math.sin(4 * math.pi * phase))
    feet = {}
    for s, off in (("l", 0.0), ("r", 0.5)):
        q = (phase + off) % 1.0
        feet[s] = gait(q, stride, front=GAIT_FRONT if not happy else 0.21, lift=0.10 if happy else 0.085)
    # 確保腳搆得到：骨盆太高就自動放低
    hip_z0 = R("thigh_l").head_local.z
    lim = (L_TH + L_CA) * 0.985
    for s in "lr":
        ay, az = feet[s][0], feet[s][1]
        dx = FOOT_X[s] - R("thigh_" + s).head_local.x
        need = az + math.sqrt(max(0.0, lim ** 2 - ay ** 2 - dx ** 2)) - hip_z0
        pel_z = min(pel_z, need)
    yaw = 5 * math.cos(2 * math.pi * phase)              # 骨盆轉
    roll = 2.5 * math.sin(4 * math.pi * phase)
    lean = 5 if happy else 3
    body(pelvis_off=Vector((0, 0, pel_z)), pelvis_q=rz(yaw) @ ry(roll * (1 if math.sin(2 * math.pi * phase) > 0 else -1) * 0.5),
         spine=(rx(-lean * 0.4), rz(-yaw * 0.6) @ rx(-lean * 0.3), rz(-yaw * 0.6) @ rx(-lean * 0.3)),
         neck=rx(2), head=rz(0) @ rx(-2 + (3 * math.sin(4 * math.pi * phase) if happy else 0)) @ ry(4 if happy else 0),
         root=Vector((0, root_y, 0)))
    for s in "lr":
        ay, az, pitch, toe = feet[s]
        leg_ik(s, Vector((FOOT_X[s], ay + root_y, az)), pitch, toe)
    A = arm_amp if arm_amp is not None else (34 if happy else 18)
    for s, off in (("l", 0.0), ("r", 0.5)):
        sw = -A * math.cos(2 * math.pi * (phase + off)) * (ARM_L if s == "l" else 1.0)     # 和同側腳相反
        up0, lo0 = REST_ARM[s]
        up = rx(sw) @ up0
        bend = 18 + (A * 0.6) * max(0.0, math.sin(-2 * math.pi * (phase + off) + math.pi / 2)) + (12 if happy else 0)
        lo = rx(sw + bend) @ Vector((sgn(s) * 0.05, 0.0, -1))
        arm(s, up, lo, hand=rx(-5))
    fingers(18, 12)
    # 前擺跟著大腿
    th = {}
    for s in "lr":
        d = (P["calf_" + s].head - P["thigh_" + s].head).normalized()
        th[s] = math.degrees(math.atan2(d.y, -d.z))
    chains(t, {c: chain_swing(c, th) for c in CHAINS}, amp=1.2)


def chain_swing(c, th):
    """走路時布料鏈跟著大腿：名稱有 front → 跟同側大腿、back → 一半、side → 0.75；
    披風類（cape／cloak／shawl）固定往後 6°（中間 7°）；袖子、辮子、綁帶 0。（主角 V0.3.1 的數值同這個規則）"""
    side = "l" if c.endswith("_L") else ("r" if c.endswith("_R") else None)
    tt = th[side] if side else 0.5 * (th["l"] + th["r"])
    if "front" in c: return tt * 1.0
    if "back" in c: return tt * 0.5
    if "side" in c: return tt * 0.75
    if any(k in c for k in ("cape", "cloak", "shawl")): return 7 if c.endswith("_C") else 6
    return 0.0


def stand_pose(t, breathe=1.0, sway=1.0):
    b = math.sin(2 * math.pi * t / 3.0)
    s2 = math.sin(2 * math.pi * t / 6.0)
    body(pelvis_off=Vector((0, 0, -0.012 + 0.002 * b)), pelvis_q=rz(1.5 * s2 * sway),
         spine=(rx(-1 * b * breathe), rx(-1.2 * b * breathe), rx(-1.5 * b * breathe) @ rz(-1 * s2 * sway)),
         neck=rx(1 + 0.6 * b), head=ry(1.5 * s2 * sway) @ rz(2 * s2 * sway))
    for s in "lr":
        leg_ik(s, Vector((sgn(s) * 0.12, ANKLE0[s].y + (0.04 if s == "r" else -0.02), ANKLE0[s].z)), 0, 0, knee_out=0.25)
    for s in "lr":
        up0, lo0 = REST_ARM[s]
        arm(s, rx(1.5 * b) @ up0, rx(1.5 * b) @ lo0, hand=rx(-8))
    fingers(22, 14)
    chains(t, {}, amp=0.5)


# ===================== 各動作 =====================
def make_idle():
    act = new_action("idle"); N = 90
    for f in range(N + 1):
        stand_pose(f / FPS); key_all(f)
    finish(act, True)


def make_walk(name, happy):
    act = new_action(name)
    N = 24 if happy else WALK_N                   # 一個步態週期的格數
    T = N / FPS; stride = SPEED * T
    for f in range(N + 1):
        ph = f / N
        walk_pose(ph, stride, happy=happy, t=f / FPS); key_all(f)
    print(name, "步態週期 %.3f s，步幅 %.3f m（%.2f m/s）" % (T, stride, stride / T))
    finish(act, True)


def make_wave():
    act = new_action("wave"); N = 60
    for f in range(N + 1):
        t = f / FPS
        stand_pose(t, 1.0, 0.4)
        e = min(1.0, f / 12) if f < 48 else max(0.0, (N - f) / 12)
        e = e * e * (3 - 2 * e)
        w = math.sin(2 * math.pi * (t - 0.4) * 2.2) if 12 <= f <= 48 else 0
        up0, lo0 = REST_ARM["r"]
        up = up0.lerp(Vector((0.55, 0.15, 0.85)), e)
        lo = lo0.lerp(rz(0) @ Vector((0.05 + 0.35 * w, 0.12, 1.0)), e)
        arm("r", up, lo, twist_up=0, twist_lo=-60 * e, hand=ry(-10 * w * e))
        for n in [x for x in FINGERS if x.endswith("_r")]:
            P[n].rotation_quaternion = Quaternion((1, 0, 0), math.radians(22 * (1 - e) + 3 * e))
        set_rot("head", ry(-4 * e) @ rx(-3 * e)); upd()
        key_all(f)
    finish(act, False)


def make_cast():
    act = new_action("cast"); N = 45
    for f in range(N + 1):
        t = f / FPS
        # 0-14 蓄力（手收到胸前）、14-22 往前推、22-34 停住、34-45 回來
        if f < 14:
            k = f / 14; a, b = 0.0, k
        elif f < 22:
            k = (f - 14) / 8; a, b = k, 1.0
        elif f < 34:
            a, b = 1.0, 1.0
        else:
            k = (f - 34) / 11; a, b = 1 - k, 1 - k
        a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b)
        lean = -6 * b + 10 * a
        body(pelvis_off=Vector((0, 0.02 * a, -0.02 * b)), pelvis_q=rz(0),
             spine=(rx(lean * 0.3), rx(lean * 0.3), rx(lean * 0.4)), neck=rx(-lean * 0.3), head=rx(-lean * 0.2))
        for s in "lr":
            fy = 0.13 if s == "l" else -0.05
            leg_ik(s, Vector((sgn(s) * 0.13, ANKLE0[s].y + fy, ANKLE0[s].z)), 0, 0, knee_out=0.3)
        for s in "lr":
            up0, lo0 = REST_ARM[s]
            # 蓄力：手肘往後、手在胸前；推出：雙臂往前伸直、手掌向前
            up_c = Vector((sgn(s) * 0.55, -0.35, -0.75)); lo_c = Vector((-sgn(s) * 0.45, 0.85, 0.15))
            up_p = Vector((sgn(s) * 0.18, 1.0, 0.05)); lo_p = Vector((-sgn(s) * 0.05, 1.0, 0.08))
            up = up0.lerp(up_c, b * (1 - a)).lerp(up_p, a)
            lo = lo0.lerp(lo_c, b * (1 - a)).lerp(lo_p, a)
            arm(s, up, lo, twist_lo=sgn(s) * -70 * a, hand=rx(55 * a))
        for n in FINGERS:
            P[n].rotation_quaternion = Quaternion((1, 0, 0), math.radians(25 * (1 - a) - 6 * a))
        for n in THUMBS:
            P[n].rotation_quaternion = Quaternion((1, 0, 0), math.radians(10))
        upd()
        chains(t, {"cloth_cape_L": 12 * a, "cloth_cape_C": 14 * a, "cloth_cape_R": 12 * a,
                   "cloth_robe_front_L": -4 * a, "cloth_robe_front_R": -4 * a}, amp=0.8)
        key_all(f)
    finish(act, False)


def make_talk():
    act = new_action("talk"); N = 90
    for f in range(N + 1):
        t = f / FPS
        stand_pose(t, 1.0, 0.6)
        g1 = 0.5 - 0.5 * math.cos(2 * math.pi * t / 3.0)          # 右手手勢
        g2 = 0.5 - 0.5 * math.cos(2 * math.pi * (t / 3.0 + 0.35))
        up0, lo0 = REST_ARM["r"]
        arm("r", up0.lerp(Vector((0.35, 0.25, -0.9)), 0.6 + 0.3 * g1), lo0.lerp(Vector((-0.25, 1.0, 0.25 + 0.2 * math.sin(2 * math.pi * t * 0.66))), 0.7 + 0.3 * g1),
            twist_lo=-50, hand=rx(10 * g1) @ ry(10 * math.sin(2 * math.pi * t * 0.66)))
        upl, lol = REST_ARM["l"]
        arm("l", upl.lerp(Vector((-0.3, 0.15, -0.95)), 0.4 * g2), lol.lerp(Vector((0.25, 1.0, 0.0)), 0.55 * g2), twist_lo=40 * g2)
        set_rot("head", ry(3 * math.sin(2 * math.pi * t / 1.5)) @ rx(2 * math.sin(2 * math.pi * t / 0.75)) @ rz(4 * math.sin(2 * math.pi * t / 3)))
        for n in [x for x in FINGERS if x.endswith("_r")]:
            P[n].rotation_quaternion = Quaternion((1, 0, 0), math.radians(10 + 15 * (1 - g1)))
        upd(); key_all(f)
    finish(act, True)


def make_enter():
    """推門走進去：先走一步、右手推門、再往前走（Root 往前移）。"""
    act = new_action("enter")
    N_PUSH = 30                         # 0-30 站著伸手推門
    N_WALK = 52                          # 2 個步態週期
    N_STOP = 14
    Tg = 26 / FPS; stride = SPEED * Tg
    total = N_PUSH + N_WALK + N_STOP
    G0 = gait(0.0, stride, front=0.22, lift=0.085); GR = gait(0.5, stride, front=0.22, lift=0.085)
    ROOT0 = ANKLE0["r"].y - GR[0]
    for f in range(total + 1):
        t = f / FPS
        if f <= N_PUSH:
            # 先跨左腳成弓步（右腳不動，Root 跟著往前），再伸右手推門
            k = f / N_PUSH
            e1 = min(1, k / 0.5); e1 = e1 * e1 * (3 - 2 * e1)
            e2 = max(0, (k - 0.5) / 0.5); e2 = e2 * e2 * (3 - 2 * e2)
            ry_ = ROOT0 * e1
            body(pelvis_off=Vector((0, 0.03 * e2, -0.02 - 0.01 * e1)), spine=(rx(-3 * e2), rx(-3 * e2), rx(-2 * e2) @ rz(-6 * e1)),
                 neck=rx(1), head=rx(-2), root=Vector((0, ry_, 0)))
            ly = ANKLE0["l"].y + (ROOT0 + G0[0] - ANKLE0["l"].y) * e1
            lz = ANKLE0["l"].z + (G0[1] - ANKLE0["l"].z) * e1 + 0.07 * math.sin(math.pi * e1)
            leg_ik("l", Vector((FOOT_X["l"], ly, lz)), G0[2] * e1, 0)
            leg_ik("r", Vector((FOOT_X["r"], ANKLE0["r"].y + (GR[0] + ROOT0 - ANKLE0["r"].y), ANKLE0["r"].z + (GR[1] - ANKLE0["r"].z) * e1)), GR[2] * e1, GR[3] * e1)
            up0, lo0 = REST_ARM["r"]
            up = up0.lerp(Vector((0.25, 1.0, 0.15)), e1)
            lo = lo0.lerp(Vector((0.0, 1.0, 0.35)), e1).lerp(Vector((0.02, 1.0, 0.1)), e2)
            arm("r", up, lo, twist_lo=-75 * e1, hand=rx(60 * e1))
            upl, lol = REST_ARM["l"]; arm("l", upl, lol, hand=rx(-8))
            fingers(22, 14)
            chains(t, {}, amp=0.5)
        else:
            tw = (f - N_PUSH) / FPS
            # 速度：前 0.3 s 加速，最後 N_STOP 格減速
            def dist(tt):
                ramp = 0.3; Tw = N_WALK / FPS; Ts = N_STOP / FPS
                if tt < ramp:
                    return SPEED * tt * tt / (2 * ramp)
                d = SPEED * ramp / 2
                if tt < ramp + Tw - ramp:
                    return d + SPEED * (tt - ramp)
                d += SPEED * (Tw - ramp)
                x = min(tt - Tw, Ts)
                return d + SPEED * (x - x * x / (2 * Ts))
            d = dist(tw)
            ph = d / stride                 # 從左腳在前（弓步）起步，兩腳都著地
            walk_pose(ph, stride, root_y=ROOT0 + d, t=t, arm_amp=18 * min(1, tw / 0.4))
            # Root 往前 = d；walk_pose 的腳是相對身體 → 加 root 就是世界固定
        key_all(f)
    finish(act, False)


def make_lean_out():
    """在門口或窗口探出上半身、揮手招呼（循環 3 秒）：腳不動，骨盆往前、上身前傾＋往右探，
    左手扶著門框／窗台（身體前下方），右手舉高揮手，頭抬起來看前面。"""
    act = new_action("lean_out"); N = 90
    for f in range(N + 1):
        t = f / FPS
        b = math.sin(2 * math.pi * t / 3.0)                  # 3 秒一次：探出多一點、再收回一點
        lean = 28 + 3 * b
        body(pelvis_off=Vector((0, 0.035 + 0.008 * b, -0.025)), pelvis_q=rx(-5) @ rz(-4),
             spine=(rx(-lean * 0.25) @ ry(3), rx(-lean * 0.35) @ ry(4) @ rz(-3), rx(-lean * 0.4) @ ry(4) @ rz(-4)),
             neck=rx(lean * 0.35), head=rx(lean * 0.3 + 2 * math.sin(2 * math.pi * t / 1.5)) @ ry(-3) @ rz(5 * math.sin(2 * math.pi * t / 3.0)))
        for s in "lr":
            leg_ik(s, Vector((sgn(s) * 0.12, ANKLE0[s].y + (0.02 if s == "r" else -0.03), ANKLE0[s].z)), 0, 0, knee_out=0.25)
        # 左手扶門框（前下方）；左手拿著東西（花籃）的角色就維持下垂
        if GRIP_L is None:
            arm("l", Vector((-0.25, 0.55, -0.8)), Vector((-0.05, 0.95, -0.25)), twist_lo=30, hand=rx(-25))
        else:
            arm("l", REST_ARM["l"][0], REST_ARM["l"][1], hand=rx(-8))
        # 右手舉高揮手（左右擺）
        w = math.sin(2 * math.pi * t * 2.0)
        arm("r", Vector((0.6, 0.25, 0.75)), Vector((0.08 + 0.35 * w, 0.2, 1.0)), twist_lo=-60, hand=ry(-10 * w))
        fingers(22, 14)
        for n in [x for x in FINGERS if x.endswith("_r")]:
            P[n].rotation_quaternion = Quaternion((1, 0, 0), math.radians(4))
        upd()
        th = {}
        for s in "lr":
            d = (P["calf_" + s].head - P["thigh_" + s].head).normalized()
            th[s] = math.degrees(math.atan2(d.y, -d.z))
        # 布料鏈：前片跟著大腿（不穿進腿）、披風類往後一點
        chains(t, {c: (8 if any(k in c for k in ("cape", "cloak", "shawl")) else chain_swing(c, th) + (lean * 0.3 if "front" in c else 0)) for c in CHAINS}, amp=0.6)
        key_all(f)
    finish(act, True)


def place_hand_props():
    """手上拿的東西（剛體綁在手骨）：在 idle 第 0 格的姿勢下，把物件擺到手掌握點、保持直立；
    換算回骨架靜止姿勢的位置（mesh 是 100% 綁手骨，所以動畫裡會跟著手走）。"""
    for spec in CFG.get("hand_props", []):
        ob = bpy.data.objects[NAME + "_" + spec["obj"]]
        bn = spec["bone"]
        act = bpy.data.actions.get(spec.get("action", "idle"))
        rig.animation_data.action = act; sc.frame_set(0); upd()
        Mp = rig.matrix_world @ P[bn].matrix
        Mr = rig.matrix_world @ R(bn).matrix_local
        grip = Mp @ Vector((0, spec.get("along", 0.07), spec.get("palm", 0.0)))
        X = (Mr @ Mp.inverted())
        T = Matrix.Translation(grip)
        me = ob.data
        for v in me.vertices:
            v.co = X @ (T @ v.co)
        me.update()
        rig.animation_data.action = None
        print("手持物件", ob.name, "握點", tuple(round(c, 3) for c in grip))


MAKERS = {"idle": make_idle, "walk": lambda: make_walk("walk", False), "walk_happy": lambda: make_walk("walk_happy", True),
          "wave": make_wave, "cast": make_cast, "talk": make_talk, "enter": make_enter, "lean_out": make_lean_out}
for a in CFG.get("actions", ["idle", "walk", "walk_happy", "wave", "cast", "talk", "enter"]):
    MAKERS[a]()
place_hand_props()

for m in mods:
    m.show_viewport = True
reset()
save(OUT)
print("DONE", OUT)
