# -*- coding: utf-8 -*-
"""
舊肩甲（13-guard.glb 裡的 guard13_pauldron_l）vs SolidCraft 肩甲 對照圖＋數字。
不用 Blender：trimesh 讀檔，numpy 自己做正交投影＋Z-buffer 平塗光影，PIL 存圖。

    C:/Users/ethan/Tools/solidcraft/venv/Scripts/python.exe -I compare.py
輸出：out/compare.png（上排舊、下排新；正面／外側面／3/4）
印出：三角形數、外框、各視角輪廓重疊率（IoU）——用數字驗收，不靠看圖。
"""
import os
import sys

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
OLD = os.path.join(ROOT, "assets", "models", "chars", "13-guard.glb")
NEW = os.path.join(HERE, "out", "guard13_pauldron_l.glb")
PNG = os.path.join(HERE, "out", "compare.png")
SIZE = 420           # 每格像素
PX_PER_M = 1700      # 比例尺：1 公尺 = 1700 像素（兩排同比例）


def load_old():
    s = trimesh.load(OLD, force="scene", process=False)
    out = {}
    for node in s.graph.nodes_geometry:
        M, g = s.graph[node]
        if g in ("guard13_pauldron_l", "guard13_pauldron_l_1"):
            m = s.geometry[g].copy()
            m.apply_transform(M)
            out["steel" if g.endswith("_l") else "brass"] = m
    return out


def load_new(path=NEW):
    s = trimesh.load(path, force="scene", process=False)
    out = {}
    for node in s.graph.nodes_geometry:
        M, g = s.graph[node]
        m = s.geometry[g].copy()
        m.apply_transform(M)
        out["brass" if g.endswith("rivets") else "steel"] = m
    return out


def view_basis(name):
    """回傳 (right, up, forward)。角色面向 -Z。"""
    if name == "正面":
        f = np.array([0, 0, 1.0])            # 從角色前方往後看
    elif name == "外側面":
        f = np.array([1.0, 0, 0])            # 左肩甲在 -X，從外側往 +X 看
    else:                                    # 3/4：前左上方
        f = np.array([1.0, -0.35, 1.0])
    f = f / np.linalg.norm(f)
    up0 = np.array([0, 1.0, 0])
    r = np.cross(f, up0); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return r, u, f


def render(parts, view, center):
    r, u, f = view_basis(view)
    img = np.ones((SIZE, SIZE, 3)) * 0.93
    zbuf = np.full((SIZE, SIZE), np.inf)
    mask = np.zeros((SIZE, SIZE), bool)
    light = -f * 0.6 + u * 0.6 + r * 0.3
    light /= np.linalg.norm(light)
    base = {"steel": np.array([0.55, 0.58, 0.62]), "brass": np.array([0.78, 0.6, 0.3])}
    for key, m in parts.items():
        V = m.vertices - center
        sx = V @ r * PX_PER_M + SIZE / 2
        sy = SIZE / 2 - V @ u * PX_PER_M
        sz = V @ f
        fn = m.face_normals
        shade = np.abs(fn @ light) * 0.75 + 0.25          # 雙面（舊模型是單面片）
        for tri, s_ in zip(m.faces, shade):
            xs, ys, zs = sx[tri], sy[tri], sz[tri]
            x0, x1 = int(max(np.floor(xs.min()), 0)), int(min(np.ceil(xs.max()), SIZE - 1))
            y0, y1 = int(max(np.floor(ys.min()), 0)), int(min(np.ceil(ys.max()), SIZE - 1))
            if x0 > x1 or y0 > y1:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            d = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(d) < 1e-12:
                continue
            a = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / d
            b = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / d
            c = 1 - a - b
            ins = (a >= 0) & (b >= 0) & (c >= 0)
            if not ins.any():
                continue
            z = a * zs[0] + b * zs[1] + c * zs[2]
            sub = zbuf[y0:y1 + 1, x0:x1 + 1]
            w = ins & (z < sub)
            sub[w] = z[w]
            img[y0:y1 + 1, x0:x1 + 1][w] = base[key] * s_
            mask[y0:y1 + 1, x0:x1 + 1] |= ins
    return (img * 255).clip(0, 255).astype(np.uint8), mask


def font(sz):
    for p in (r"C:/Windows/Fonts/msjh.ttc", r"C:/Windows/Fonts/mingliu.ttc"):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def main(new_path=NEW, png=PNG):
    old, new = load_old(), load_new(new_path)
    allv = np.vstack([m.vertices for m in list(old.values()) + list(new.values())])
    center = (allv.min(0) + allv.max(0)) / 2
    views = ["正面", "外側面", "3/4"]
    tri_old = {k: len(m.faces) for k, m in old.items()}
    tri_new = {k: len(m.faces) for k, m in new.items()}
    print("三角形  舊:", tri_old, "合計", sum(tri_old.values()), "  新:", tri_new, "合計", sum(tri_new.values()))
    for k in ("steel",):
        print("外框(m) 舊", old[k].bounds.round(3).tolist(), " 新", new[k].bounds.round(3).tolist())
        print("尺寸(m) 舊", old[k].extents.round(3).tolist(), " 新", new[k].extents.round(3).tolist())
    head = 40
    sheet = Image.new("RGB", (SIZE * 3, head + SIZE * 2 + 30), (255, 255, 255))
    dr = ImageDraw.Draw(sheet)
    F, Fs = font(22), font(16)
    for j, v in enumerate(views):
        io, mo = render(old, v, center)
        im, mn = render(new, v, center)
        iou = (mo & mn).sum() / max((mo | mn).sum(), 1)
        print(f"{v}：輪廓重疊 IoU {iou:.3f}（舊 {mo.sum()} px，新 {mn.sum()} px）")
        sheet.paste(Image.fromarray(io), (j * SIZE, head))
        sheet.paste(Image.fromarray(im), (j * SIZE, head + SIZE))
        dr.text((j * SIZE + 10, 8), f"{v}（輪廓重疊 {iou:.2f}）", fill=(0, 0, 0), font=F)
    dr.text((8, head + 6), f"舊：13-guard.glb  {sum(tri_old.values())} 三角形（單面片，3 片）", fill=(150, 0, 0), font=Fs)
    dr.text((8, head + SIZE + 6), f"新：SolidCraft  {sum(tri_new.values())} 三角形（實心，4 片＋捲邊＋8 鉚釘）",
            fill=(0, 90, 150), font=Fs)
    dr.text((8, head + 2 * SIZE + 6), f"同比例正交投影，1 格 = {SIZE / PX_PER_M * 100:.1f} cm 寬", fill=(80, 80, 80), font=Fs)
    sheet.save(png)
    print("存檔", png)


if __name__ == "__main__":
    main(*(sys.argv[1:3]))
