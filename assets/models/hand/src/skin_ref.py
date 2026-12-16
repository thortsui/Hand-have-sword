# -*- coding: utf-8 -*-
"""V0.3.17b：從主角 01-hero 取樣膚色（在 Blender 裡跑，MCP exec）
  寫實：assets/models/chars/01-hero.glb（高）的 M_skin（手）、M_face（臉）貼圖
  動漫：assets/models/chars/01-hero_toon_m.glb（中）的 M_toon 貼圖
做法：手＝權重主要在 hand_*／手指骨頭的頂點所在的面；臉＝M_face 的面。取這些面每個角（loop）的 UV 在貼圖上的像素（sRGB），
  再去掉離群（嘴唇偏紅、眉眼偏暗）：只留 L* 與 a* 都在 20～80 百分位的像素，取中位數。
輸出：assets/models/hand/work/skin_ref.json（sRGB 0～1、Lab）"""
import bpy, json, numpy as np
ROOT = r'D:/Documents/ThorWorkSpace/MR Sword game'
HAND_KEYS = ('hand_', 'thumb_', 'index_', 'middle_', 'ring_', 'pinky_')


def srgb2lab(c):
    c = np.asarray(c, float)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = lin @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def tex_of(mat):
    bs = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    lk = bs.inputs['Base Color'].links
    n = lk[0].from_node
    while n.type != 'TEX_IMAGE':
        n = next(l.from_node for i in n.inputs for l in i.links)
    return n.image


def sample(obj, mat_name, vert_mask=None):
    me = obj.data; mi = [m.name for m in me.materials].index(next(m for m in [mm.name for mm in me.materials] if m.startswith(mat_name)))
    img = tex_of(me.materials[mi]); W, H = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(H, W, img.channels)[..., :3]
    uvl = me.uv_layers.active.data; out = []
    for p in me.polygons:
        if p.material_index != mi: continue
        if vert_mask is not None and not all(vert_mask[v] for v in p.vertices): continue
        for li in p.loop_indices:
            u, v = uvl[li].uv; x = min(W - 1, max(0, int(u % 1 * W))); y = min(H - 1, max(0, int(v % 1 * H)))
            out.append(px[y, x])
    P = np.array(out); lab = srgb2lab(P)
    lo, hi = np.percentile(lab[:, 0], [20, 80]); alo, ahi = np.percentile(lab[:, 1], [20, 80])
    keep = (lab[:, 0] >= lo) & (lab[:, 0] <= hi) & (lab[:, 1] >= alo) & (lab[:, 1] <= ahi)
    med = np.median(P[keep], 0)
    return {'srgb': [round(float(x), 4) for x in med], 'lab': [round(float(x), 2) for x in srgb2lab(med)], 'n_px': int(keep.sum()), 'n_all': int(len(P)), 'image': img.name}


def hand_mask(obj):
    me = obj.data; gi = {g.index: g.name for g in obj.vertex_groups}
    m = np.zeros(len(me.vertices), bool)
    for v in me.vertices:
        w = sum(g.weight for g in v.groups if gi[g.group].lower().startswith(HAND_KEYS))
        m[v.index] = w > 0.5
    return m


def imp(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before and o.type == 'MESH']


def run():
    sc = bpy.data.scenes.get('hero') or bpy.data.scenes.new('hero'); bpy.context.window.scene = sc
    res = {}
    body = next((o for o in sc.objects if o.type == 'MESH' and any(m and m.name.startswith('M_skin') for m in o.data.materials)), None)
    if body is None: body = next(o for o in imp(ROOT + '/assets/models/chars/01-hero.glb') if any(m.name.startswith('M_skin') for m in o.data.materials))
    hm = hand_mask(body)
    res['real_hand'] = sample(body, 'M_skin', hm); res['real_face'] = sample(body, 'M_face')
    res['real_hand']['verts'] = int(hm.sum())
    toon = next((o for o in sc.objects if o.type == 'MESH' and any(m and m.name.startswith('M_toon') for m in o.data.materials)), None)
    if toon is None: toon = next(o for o in imp(ROOT + '/assets/models/chars/01-hero_toon_m.glb') if any(m.name.startswith('M_toon') for m in o.data.materials))
    tm = hand_mask(toon)
    res['toon_hand'] = sample(toon, 'M_toon', tm); res['toon_hand']['verts'] = int(tm.sum())
    json.dump(res, open(ROOT + '/assets/models/hand/work/skin_ref.json', 'w'), indent=1)
    print(json.dumps(res))


if __name__ == '__main__':
    run()
