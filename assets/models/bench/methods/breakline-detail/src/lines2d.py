# -*- coding: utf-8 -*-
# breakline-detail 第 1 步（一般 python，不用 Blender）：從概念圖抽強邊緣 → 斷線折線 → 換到基準算圖的像素座標。
#   python lines2d.py <id,...|monsters> [--gain 1.0] [--out <資料夾>]
# 輸出 <out>/<id>_lines.json：相機（取自 results/baseline/entries/<id>.json）、算圖大小、每條斷線（算圖像素座標點、種類 groove/ridge、強度）。
# 對齊方式跟 bench 一樣：基準算圖的 alpha 對概念圖剪影做等比縮放＋平移（bench_score.align），畫布＝s×算圖＋t。
import os, sys, json, math
import numpy as np, cv2
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
BENCH = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, BENCH)
import bench_score as B  # noqa: E402  （只用量測函式，不改評分程式）

ROOT = B.ROOT
RAW = os.path.join(BENCH, "results", "baseline", "raw")
ENT = os.path.join(BENCH, "results", "baseline", "entries")

# ---- 參數（NOTES.md 有說明）
CANNY_LO, CANNY_HI = 8, 20        # L*×2.55 的 Canny 門檻（概念圖手繪線）
INNER_ERODE = 7                   # 跟 bench 細節量測一樣：只看剪影內縮 7 px 的區域（不要拿外輪廓當斷線）
MIN_LEN = 10                      # 斷線最短（畫布 px）
APPROX_EPS = 1.6                  # 折線簡化（畫布 px）
EXIST_R = 2                       # 基準算圖在這個半徑內已經有邊緣 → 那一段不用再刻
TARGET = 0.95                     # 目標細節比（< 1，避免刻過頭變成雜訊）
PX_PER_LEN = 4.0                  # 估計：每 1 px 斷線長度（畫布座標）在算圖上增加多少邊緣像素（第一輪的猜測，之後用 gain 校正）


def trace(edge):
    """把 1 px 寬的邊緣圖拆成有順序的折線（從端點走，遇到分叉就另開一條）。"""
    E = edge.copy().astype(np.uint8); H, W = E.shape; out = []
    nb = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]

    def deg(y, x):
        return sum(1 for dy, dx in nb if 0 <= y + dy < H and 0 <= x + dx < W and E[y + dy, x + dx])
    while True:
        ys, xs = np.nonzero(E)
        if not len(ys): break
        start = None
        for y, x in zip(ys, xs):
            if deg(y, x) == 1: start = (y, x); break
        if start is None: start = (ys[0], xs[0])
        path = [start]; E[start] = 0; y, x = start
        while True:
            nxt = None
            for dy, dx in nb:
                yy, xx = y + dy, x + dx
                if 0 <= yy < H and 0 <= xx < W and E[yy, xx]: nxt = (yy, xx); break
            if nxt is None: break
            E[nxt] = 0; path.append(nxt); y, x = nxt
        if len(path) >= 3: out.append(np.array([(p[1], p[0]) for p in path], np.float32))
    return out


def plen(P): return float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum()) if len(P) > 1 else 0.0


def run(eid, gain=1.0, outdir=None, refs=None):
    e = next(r for r in refs if r["id"] == eid)
    ent = json.load(open(os.path.join(ENT, eid + ".json"), encoding="utf8")); sc = ent["scores"]
    C = B.concept_ref(e); cm, crgb = C["mask"], C["rgb"]
    rim = Image.open(os.path.join(RAW, eid, "render.png")).convert("RGBA")
    iou, s, tx, ty = B.align(rim.split()[3], cm)
    # 概念圖 L*、Canny
    L = B.srgb_to_lab(crgb)[..., 0].astype(np.float32)
    L8 = cv2.GaussianBlur(np.clip(L * 2.55, 0, 255).astype(np.uint8), (0, 0), 1.0)
    ed = cv2.Canny(L8, CANNY_LO * 2.55, CANNY_HI * 2.55, L2gradient=True) > 0
    inner = B.erode(cm, INNER_ERODE); ed &= inner
    # 基準算圖（放到畫布）已經有的邊緣 → 不重複刻
    W, H = C["W"], C["H"]; aff = (1 / s, 0, -tx / s, 0, 1 / s, -ty / s)
    rw = rim.transform((W, H), Image.AFFINE, aff, resample=Image.BILINEAR)
    bg = Image.new("RGBA", (W, H), C["bg"] + (255,)); rrgb = np.asarray(Image.alpha_composite(bg, rw).convert("RGB"))
    _, _, _, rmag = B.gray_edges(rrgb)
    have = cv2.dilate((rmag > 6).astype(np.uint8), np.ones((2 * EXIST_R + 1,) * 2, np.uint8)) > 0
    rmask = np.asarray(rw.split()[3]) >= 128
    ed &= ~have & B.erode(rmask, 3)
    # 梯度強度、線型（中心比兩側暗＝刻溝；亮＝凸稜；單邊＝溝）
    gx = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3) / 8; gy = cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3) / 8
    mag = np.hypot(gx, gy)
    lines = []
    for P in trace(ed):
        if plen(P) < MIN_LEN: continue
        A = cv2.approxPolyDP(P.reshape(-1, 1, 2), APPROX_EPS, False).reshape(-1, 2).astype(np.float32)
        if len(A) < 2: continue
        ii = P.astype(int); strength = float(mag[ii[:, 1], ii[:, 0]].mean())
        # 線型：沿法線 ±3 px 取 L*
        t = np.gradient(P, axis=0); t /= (np.linalg.norm(t, axis=1, keepdims=True) + 1e-6); nrm = np.stack([-t[:, 1], t[:, 0]], 1)
        def samp(Q):
            q = np.clip(np.round(Q).astype(int), 0, [W - 1, H - 1]); return L[q[:, 1], q[:, 0]]
        c0, a, b = samp(P), samp(P + 3 * nrm), samp(P - 3 * nrm)
        dc = float(np.median(c0 - (a + b) / 2))
        kind = "ridge" if dc > 3 else "groove"
        R = (A - [tx, ty]) / s   # 畫布 → 算圖像素
        lines.append(dict(pts=R.round(2).tolist(), canvas=A.round(1).tolist(), kind=kind, strength=round(strength, 2),
                          len_canvas=round(plen(A), 1), dc=round(dc, 1)))
    lines.sort(key=lambda l: -l["strength"] * l["len_canvas"])
    # 長度預算：補到 TARGET 細節比
    area = float(B.erode(cm, INNER_ERODE).sum())
    need = max(0.0, TARGET * sc["edge_c"] - sc["edge_r"]) * area
    budget = gain * need / PX_PER_LEN
    acc, chosen = 0.0, []
    for l in lines:
        if acc >= budget: break
        chosen.append(l); acc += l["len_canvas"]
    meta = dict(id=eid, model=e["model"], camera=ent["camera"], res=B.CRE_RES, align=dict(iou=iou, s=s, tx=tx, ty=ty),
                edge_c=sc["edge_c"], edge_r=sc["edge_r"], edge_ratio=sc["edge_ratio"], gain=gain, budget_len=round(budget, 1),
                n_candidates=len(lines), cand_len=round(sum(l["len_canvas"] for l in lines), 1), chosen_len=round(acc, 1),
                tris=ent["tris"], n_chosen=len(chosen), lines=lines)  # 全部候選（強度×長度排序）；carve.py 依 --gain×budget_len 取前面的
    od = outdir or os.path.join(HERE, "..", "work"); os.makedirs(od, exist_ok=True)
    json.dump(meta, open(os.path.join(od, eid + "_lines.json"), "w", encoding="utf8"), ensure_ascii=False)
    # 除錯圖：概念圖＋選到的斷線
    dbg = crgb.copy()
    for l in lines: cv2.polylines(dbg, [np.array(l["canvas"], np.int32)], False, (120, 120, 120), 1)
    for l in chosen: cv2.polylines(dbg, [np.array(l["canvas"], np.int32)], False, (255, 40, 40) if l["kind"] == "groove" else (40, 200, 255), 1)
    Image.fromarray(dbg).save(os.path.join(od, eid + "_lines.png"))
    print("%-12s 候選 %3d 條/%6.0f px  需要 %6.0f px  選 %3d 條/%6.0f px  ratio %.2f" % (eid, len(lines), meta["cand_len"], budget, len(chosen), acc, sc["edge_ratio"]))
    return meta


if __name__ == "__main__":
    a = sys.argv[1:]; sel = a[0]
    gain = float(a[a.index("--gain") + 1]) if "--gain" in a else 1.0
    od = a[a.index("--out") + 1] if "--out" in a else None
    refs = B.load_refs(); ids = [e["id"] for e in B.select(sel, refs)]
    gains = {}
    if "--gains" in a: gains = json.load(open(a[a.index("--gains") + 1], encoding="utf8"))
    for i in ids: run(i, gains.get(i, gain), od, refs)
