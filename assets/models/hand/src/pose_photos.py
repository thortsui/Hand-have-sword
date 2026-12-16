# -*- coding: utf-8 -*-
"""V0.3.17d：使用者三張彎曲手勢照片 → 關節角度表、模型座標的目標點、同角度相機（本機；照片不出 ref_private/）
照片是前鏡頭鏡像（右手手心朝上，畫面上拇指卻在左、MediaPipe 認成 Left）→ 先左右翻回來（像素 x→W−x、世界 x→−x）。
目標點：MediaPipe 世界座標（公尺）用手掌 5 點（手腕、四指 MCP）做相似變換（Procrustes：旋轉＋等比縮放＋平移）到模型 LVN（mm）。
相機：21 個目標點（LVN）→ 照片像素 的最小平方正交投影（2×3＋平移），兩列＝畫面右、畫面下在 LVN 裡的方向。
角度：屈曲角＝相鄰兩節方向的夾角（0＝伸直）；MCP 用「手腕→MCP」當前一節（近似掌骨方向）；拇指 CMC 用「手腕→CMC」。
輸出：work/pose_photos.json（不含照片；角度、目標點、相機）"""
import os, sys, json
import numpy as np
from PIL import Image, ImageOps
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from hand_lib import Ref, Hand, adjust_skeleton, REF_PRIVATE, ROOT, FINGERS
WORK = ROOT + '/assets/models/hand/work'
POSES = {'user_pose_four_thumbin': '四指伸直、拇指彎進手心', 'user_pose_two_fingers': '食指＋中指伸直、其餘彎、拇指壓住', 'user_pose_index_up': '只伸食指、其餘握起、拇指壓中指'}
MP = ['wrist', 'thumb-metacarpal', 'thumb-phalanx-proximal', 'thumb-phalanx-distal', 'thumb-tip'] + [f'{f}-finger-{s}' for f in FINGERS for s in ['phalanx-proximal', 'phalanx-intermediate', 'phalanx-distal', 'tip']]
CH = {'thumb': [0, 1, 2, 3, 4], 'index': [0, 5, 6, 7, 8], 'middle': [0, 9, 10, 11, 12], 'ring': [0, 13, 14, 15, 16], 'pinky': [0, 17, 18, 19, 20]}
H = Hand(adjust_skeleton(Ref())); Lv = H.ref.lvn
d = json.load(open(REF_PRIVATE + '/landmarks_poses.json'))


def ang(a, b):
    a = a / np.linalg.norm(a); b = b / np.linalg.norm(b); return float(np.degrees(np.arccos(np.clip(a @ b, -1, 1))))


def procrustes(A, B):   # 找 s,R,t 讓 s·R·A＋t ≈ B（允許鏡射，之後再檢查）
    ma, mb = A.mean(0), B.mean(0); A0, B0 = A - ma, B - mb
    U, S, Vt = np.linalg.svd(A0.T @ B0); R = (U @ Vt).T
    if np.linalg.det(R) < 0:   # 不允許鏡射：照片已經翻回右手
        Vt[-1] *= -1; R = (U @ Vt).T
    s = S.sum() / (A0 ** 2).sum(); return s, R, mb - s * R @ ma


out = {}
for nm, zh in POSES.items():
    v = d[nm]; W, Hh = v['size']
    px = np.array(v['px'])[:, :2].copy(); px[:, 0] = W - px[:, 0]
    # V0.3.17d：MediaPipe 的世界座標太跳（伸直的食指 DIP 量成 38°）→ 改用影像座標的 3D（x、y 像素＋z＝相對深度×寬，同一個比例），
    #   影像平面內很準，深度方向靠 z；也讓同角度相機變成正交投影＝把 z 丟掉
    wl = np.array(v['px'], float).copy(); wl[:, 0] = W - wl[:, 0]; wl[:, 1] *= -1; wl[:, 2] *= -1   # x 右、y 上、z 朝相機（右手座標；z 不翻的話彎下的手指會跑到手背那側）
    ang_t = {}
    for f, c in CH.items():
        P = wl[c]; segs = [P[k + 1] - P[k] for k in range(4)]
        names = ['CMC', 'MCP', 'IP'] if f == 'thumb' else ['MCP', 'PIP', 'DIP']
        ang_t[f] = {n: round(ang(segs[k], segs[k + 1]), 1) for k, n in enumerate(names)}
    # 世界座標 → LVN（手掌 5 點）
    ks = [0, 5, 9, 13, 17]; B = np.array([Lv[MP[k]] for k in ks])
    s, R, t = procrustes(wl[ks], B); T = (s * (R @ wl.T)).T + t
    fit = float(np.abs((s * (R @ wl[ks].T)).T + t - B).max())
    # 拇指要在 +L 那側（右手）
    chir = float(T[4, 0] - T[0, 0])
    # 正交投影 LVN → 像素
    A = np.concatenate([T, np.ones((21, 1))], 1); M, *_ = np.linalg.lstsq(A, px, rcond=None)
    perr = float(np.linalg.norm(A @ M - px, axis=1).max())
    out[nm] = {'zh': zh, 'size': [W, Hh], 'mirrored_photo': True, 'handed_raw': v['handed'], 'angles_deg': ang_t, 'targets_LVN': {MP[k]: T[k].tolist() for k in range(21)},
               'palm_fit_mm': round(fit, 2), 'sim': {'s': float(s), 'R': R.tolist(), 't': t.tolist()}, 'thumb_tip_L_minus_wrist': round(chir, 1), 'proj': M.tolist(), 'proj_err_px': round(perr, 1), 'px': px.tolist()}
    print(nm, zh, json.dumps(ang_t, ensure_ascii=False), 'palm_fit', round(fit, 2), 'proj_err', round(perr, 1))
json.dump(out, open(WORK + '/pose_photos.json', 'w', encoding='utf8'), ensure_ascii=False, indent=1)
