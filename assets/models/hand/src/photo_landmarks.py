# -*- coding: utf-8 -*-
"""V0.3.17c：在本機用 MediaPipe Hand Landmarker 標使用者手部照片的 21 個關節點（照片不出本機、不上傳）
用法（需要另外裝 mediapipe 的 Python 3.11 venv）：python photo_landmarks.py
輸入：assets/models/hand/ref_private/user_palm.jpg、user_back.jpg（不上 git）
輸出：ref_private/landmarks.json（像素座標＋世界座標）、ref_private/lm_<名稱>.png（標點檢查圖）"""
import os, json
import sys, types
import numpy as np
# Blender 的 Python 做的 venv 載不到 cv2 的 DLL；mediapipe 只有畫圖工具用到 cv2 → 塞一個空模組
try:
    import cv2  # noqa
except Exception:
    sys.modules['cv2'] = types.ModuleType('cv2')
import mediapipe as mp
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision
from PIL import Image, ImageOps, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '../../../..'))
REF = os.path.join(HERE, '../ref_private')
TASK = os.path.join(ROOT, 'app/www/vendor/storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task')
opt = vision.HandLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=TASK), num_hands=1, min_hand_detection_confidence=0.3)
det = vision.HandLandmarker.create_from_options(opt)
NAMES = sys.argv[1:] or ['user_palm', 'user_back']
OUTJ = os.path.join(REF, 'landmarks.json' if not sys.argv[1:] else 'landmarks_poses.json')
out = {}
for nm in NAMES:
    im = ImageOps.exif_transpose(Image.open(os.path.join(REF, nm + '.jpg'))).convert('RGB'); W, H = im.size
    r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.asarray(im)))
    if not r.hand_landmarks: print(nm, '沒偵測到'); continue
    lm = [[p.x * W, p.y * H, p.z * W] for p in r.hand_landmarks[0]]
    wl = [[p.x, p.y, p.z] for p in r.hand_world_landmarks[0]]
    out[nm] = {'size': [W, H], 'px': lm, 'world': wl, 'handed': r.handedness[0][0].category_name, 'score': r.handedness[0][0].score}
    d = ImageDraw.Draw(im)
    for a, b in [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)]:
        d.line([tuple(lm[a][:2]), tuple(lm[b][:2])], fill=(255, 0, 0), width=6)
    for k, p in enumerate(lm): d.ellipse((p[0] - 12, p[1] - 12, p[0] + 12, p[1] + 12), fill=(255, 255, 0)); d.text((p[0] + 14, p[1] - 14), str(k), fill=(255, 255, 0))
    im.thumbnail((512, 512)); im.save(os.path.join(REF, f'lm_{nm}.png'))
json.dump(out, open(OUTJ, 'w'), indent=1)
print({k: (v['handed'], round(v['score'], 2)) for k, v in out.items()})
