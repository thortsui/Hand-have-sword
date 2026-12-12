# -*- coding: utf-8 -*-
# 不用 Blender 的簡易算圖（畫家演算法＋平面 Lambert，材質 baseColorFactor，不貼圖）：
# 用來檢查參考視角以外的角度（3/4 背面、側面）有沒有破面、扭曲、穿插。也產生網頁用的流程圖。
# 用法：python preview.py <id,...|monsters> [--dir 新模型資料夾]  → <dir>/_work/views/<id>.jpg（上排原模型、下排新模型）
import os, sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from sil_deform import Model, B, ROOT, BENCH, opt


def colors(m):
    j = m.g.j; cols = []
    for ins in m.inst:
        mi = ins["prim"].get("material"); c = [0.7, 0.7, 0.7]
        if mi is not None:
            c = j["materials"][mi].get("pbrMetallicRoughness", {}).get("baseColorFactor", [0.7, 0.7, 0.7, 1])[:3]
            if "baseColorTexture" in j["materials"][mi].get("pbrMetallicRoughness", {}) and c == [1, 1, 1]: c = [0.75, 0.72, 0.68]
        n = len(m.T[(m.T[:, 0] >= ins["off"]) & (m.T[:, 0] < ins["off"] + ins["n"])]); cols += [c] * n
    return np.array(cols)


def render(m, yaw, elev, S=300, bbox=None, flip=None):
    V, T = m.V, m.T; bmin, bmax = bbox if bbox else (V[T.ravel()].min(0), V[T.ravel()].max(0))
    loc, tgt, lens = B.creature_cam(dict(yaw=yaw, elev=elev, lens=50), bmin, bmax)
    px, py, z = B.project(V, loc, tgt, lens, S, S)
    f, r, u = B.look_basis(loc, tgt); L = B.nrm(-f - 0.5 * r + 0.7 * u)
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]; n = np.cross(b - a, c - a); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    ctr = (a + b + c) / 3; vd = B.nrm(loc - ctr.mean(0))
    view = B.nrm(loc) if False else None
    toward = ((loc[None] - ctr) * n).sum(1)
    shade = 0.35 + 0.65 * np.abs((n * L).sum(1))
    col = colors(m) ** (1 / 2.2) * shade[:, None]
    if flip is not None: col[flip] = np.array([1.0, 0.0, 0.9])   # 變形後翻面的三角形標洋紅色
    order = np.argsort(-z[T].mean(1))
    im = Image.new("RGB", (S, S), (235, 235, 232)); d = ImageDraw.Draw(im)
    for t in order:
        d.polygon([(px[T[t, k]], py[T[t, k]]) for k in range(3)], fill=tuple(int(v) for v in np.clip(col[t] * 255, 0, 255)))
    return im


def sheet(eid, newdir, out):
    e = {x["id"]: x for x in B.load_refs()}[eid]; v = B.load_views()[eid]
    m0 = Model(os.path.join(ROOT, e["model"])); m1 = Model(os.path.join(newdir, eid + ".glb"))
    bb = (m0.V[m0.T.ravel()].min(0), m0.V[m0.T.ravel()].max(0))
    def tn(V, T): return np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    flip = (tn(m0.V, m0.T) * tn(m1.V, m1.T)).sum(1) < 0
    angs = [(v["yaw"], v["elev"], "參考視角"), (v["yaw"] + 145, 15, "3/4 背面"), (v["yaw"] + 90, 5, "側面")]
    S = 300; im = Image.new("RGB", (S * 3, S * 2 + 56), (250, 250, 248)); d = ImageDraw.Draw(im)
    for i, (y, el, name) in enumerate(angs):
        im.paste(render(m0, y, el, S, bb), (i * S, 30)); im.paste(render(m1, y, el, S, bb, flip), (i * S, S + 30))
        d.text((i * S + 6, 6), name, fill=(0, 0, 0), font=B.font(16))
    d.text((6, S * 2 + 34), "%s　上：原模型　下：新模型（洋紅＝變形後翻面的三角形）" % eid, fill=(0, 0, 0), font=B.font(15))
    os.makedirs(os.path.dirname(out), exist_ok=True); im.save(out, quality=85)


if __name__ == "__main__":
    a = sys.argv[1:]; d = opt(a, "--dir", os.path.join(BENCH, "methods", "sil-deform"))
    ids = [e["id"] for e in B.load_refs() if e["kind"] == "creature" and not e["id"].startswith("ss-char")] if a[0] == "monsters" else a[0].split(",")
    for i in ids:
        sheet(i, d, os.path.join(d, "_work", "views", i + ".jpg")); print("ok", i, flush=True)
