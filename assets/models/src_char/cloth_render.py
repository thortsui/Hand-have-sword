# -*- coding: utf-8 -*-
# =====================================================================================================
# cloth_render.py — 修前修後對照圖（純軟體算圖，不需要 Blender／GPU）（2026-12-14 建）
# =====================================================================================================
# 用法：python cloth_render.py <修前.glb> <修後.glb> <輸出.jpg> [標題]
#   cloth_fit.py apply 會自動呼叫 compare()。
# 畫法：GLB 照骨架蒙皮擺姿勢 → 正交投影 → 三角形依深度由遠到近畫（畫家演算法）→ 面法線 Lambert 打光。
#   顏色＝材質 baseColorFactor × 貼圖平均色（看形狀、貼合用，不是最終外觀）。
#   三欄：正面（靜止 A 字）、側面（靜止）、走路抽格（側面，walk 動畫 1/4 處）；兩列：修前／修後。
#   第四欄：軀幹側面放大（看衣服離身體的距離）。
# =====================================================================================================
import sys, os, io
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from armor_fit import Model
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
plt.rcParams['font.family'] = ['Microsoft JhengHei', 'Microsoft YaHei', 'sans-serif']


def mat_colors(m):
    """每個材質的顯示顏色（0～1 RGB）。"""
    from PIL import Image
    j = m.g.j; out = {}
    for i, mt in enumerate(j.get('materials', [])):
        pb = mt.get('pbrMetallicRoughness', {}); f = np.array(pb.get('baseColorFactor', [1, 1, 1, 1])[:3], float)
        c = np.ones(3)
        t = pb.get('baseColorTexture')
        if t is not None:
            try:
                img = j['images'][j['textures'][t['index']]['source']]; bv = j['bufferViews'][img['bufferView']]
                o = bv.get('byteOffset', 0); im = Image.open(io.BytesIO(bytes(m.g.bin[o:o + bv['byteLength']]))).convert('RGB')
                im.thumbnail((64, 64)); c = np.asarray(im, float).reshape(-1, 3).mean(0) / 255
            except Exception:
                pass
        out[mt.get('name', str(i))] = np.clip(c * f ** (1 / 2.2), 0, 1)
    return out


def tris_of(m, P, cols):
    T = []; C = []
    j = m.g.j
    for p in m.prims:
        if len(p.F) == 0: continue
        mi = j['meshes'][j['nodes'][p.node]['mesh']]['primitives'][p.k].get('material')
        nm = j['materials'][mi]['name'] if mi is not None else ''
        T.append(P[p.id][p.F]); C.append(np.repeat(cols.get(nm, np.array([0.7, 0.7, 0.7]))[None], len(p.F), 0))
    return np.concatenate(T), np.concatenate(C)


def draw(ax, T, C, view, box=None):
    """view：'front'（從 −Z 看）、'side'（從角色左側 −X 看，臉朝畫面左）。"""
    if view == 'front': sx, sy, dep = -T[..., 0], T[..., 1], T[..., 2]          # 深度：z 小＝靠近鏡頭
    else: sx, sy, dep = T[..., 2], T[..., 1], T[..., 0]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    L = np.array([-0.3, 0.6, -0.75]) if view == 'front' else np.array([-0.75, 0.6, -0.3]); L /= np.linalg.norm(L)
    sh = 0.35 + 0.65 * np.abs(n @ L)
    order = np.argsort(-dep.mean(1))
    poly = np.stack([sx, sy], -1)[order]; col = np.clip(C[order] * sh[order, None], 0, 1)
    pc = PolyCollection(poly, facecolors=col, edgecolors=col, linewidths=0.15, antialiased=False)
    ax.add_collection(pc)
    if box is None: box = (sx.min() - 0.05, sx.max() + 0.05, sy.min() - 0.03, sy.max() + 0.05)
    ax.set_xlim(box[0], box[1]); ax.set_ylim(box[2], box[3]); ax.set_aspect('equal'); ax.axis('off')


def compare(src, dst, out, title=''):
    rows = []
    for path in (src, dst):
        m = Model(path); cols = mat_colors(m)
        P0, _ = m.posed()
        walk = next((a for a in ('walk', 'walk_happy') if a in m.anims), None)
        if walk:
            dur = m.anims[walk][1]; Pw, _ = m.posed(m.sample(walk, dur * 0.25))
        else: Pw = P0
        rows.append((tris_of(m, P0, cols), tris_of(m, Pw, cols)))
    fig, axs = plt.subplots(2, 4, figsize=(18, 11), gridspec_kw={'width_ratios': [1.25, 0.8, 0.8, 0.9]})
    names = ['修前', '修後']
    for r, ((T0, C0), (Tw, Cw)) in enumerate(rows):
        draw(axs[r, 0], T0, C0, 'front', (-0.75, 0.75, -0.02, 1.85))
        draw(axs[r, 1], T0, C0, 'side', (-0.45, 0.45, -0.02, 1.85))
        draw(axs[r, 2], Tw, Cw, 'side', (-0.5, 0.5, -0.02, 1.85))
        draw(axs[r, 3], T0, C0, 'side', (-0.25, 0.25, 0.75, 1.55))
        axs[r, 0].set_title(f'{names[r]}：正面', fontsize=13); axs[r, 1].set_title(f'{names[r]}：側面', fontsize=13)
        axs[r, 2].set_title(f'{names[r]}：走路抽格', fontsize=13); axs[r, 3].set_title(f'{names[r]}：軀幹側面放大', fontsize=13)
    fig.suptitle(f'{title}  布料貼合／權重／盔甲 修前修後（純色材質算圖，看形狀用）', fontsize=15)
    plt.tight_layout(); os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=90, pil_kwargs={'quality': 85}); plt.close(fig)
    print('對照圖', out)


if __name__ == '__main__':
    compare(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else '')
